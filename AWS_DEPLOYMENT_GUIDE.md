# HƯỚNG DẪN KIỂM TRA CODE VÀ CÀI ĐẶT TỪNG THÀNH PHẦN TRÊN AWS (THEO `aws.png`)

Tài liệu này đối chiếu toàn bộ mã nguồn `cloud_mysql_dbaas` với sơ đồ kiến trúc trong [aws.png](file:///c:/Users/ASUS/Desktop/cloud_mysql_dbaas/aws.png) và hướng dẫn cài đặt chi tiết từng bước cho từng thành phần từ trên xuống dưới.

---

## PHẦN 1: KẾT QUẢ KIỂM TRA MÃ NGUỒN SO VỚI `aws.png`

Sau khi rà soát toàn bộ mã nguồn Python, SQL và script hệ thống, ứng dụng **đã tương thích với kiến trúc trong `aws.png`**:

| Thành phần trên `aws.png` | Thành phần tương ứng trong mã nguồn | Trạng thái & Lưu ý |
| :--- | :--- | :--- |
| **EC2 (FE + BE API)** | [run.py](file:///c:/Users/ASUS/Desktop/cloud_mysql_dbaas/run.py), [app/\_\_init\_\_.py](file:///c:/Users/ASUS/Desktop/cloud_mysql_dbaas/app/__init__.py), `app/templates/`, `app/static/` | **Phù hợp.** Flask phục vụ cả giao diện web (FE) và API (BE) trên cổng `5000`, chạy qua Gunicorn sau Nginx (cổng `80`). Session dùng cookie ký bằng `SECRET_KEY` (stateless). |
| **Application LB** (`HTTP/HTTPS 80/443` $\rightarrow$ `Forward 80`) | Route `/health` trong [app/\_\_init\_\_.py](file:///c:/Users/ASUS/Desktop/cloud_mysql_dbaas/app/__init__.py#L93-L107) | **Phù hợp.** Route `/health` trả về HTTP `200` kèm trạng thái `mysql_data_plane` và `mysql_control_plane` để ALB kiểm tra sức khỏe. |
| **Amazon RDS (`MySQL :3306`)** | [app/config.py](file:///c:/Users/ASUS/Desktop/cloud_mysql_dbaas/app/config.py), [app/shared/mysql_connection.py](file:///c:/Users/ASUS/Desktop/cloud_mysql_dbaas/app/shared/mysql_connection.py), [app/database_workspace/service.py](file:///c:/Users/ASUS/Desktop/cloud_mysql_dbaas/app/database_workspace/service.py) | **Phù hợp (có lưu ý khi cấp quyền RDS).** Code tự động dùng chung `MYSQL_HOST` cho cả Control Plane và Data Plane nếu để trống `CONTROL_MYSQL_*`.<br/>*Lưu ý:* Trên Amazon RDS, Master user không có quyền `SUPER` trên `*.*` nên không chạy file `setup_dbaas_admin.sql` (`GRANT ALL ON *.*`) như MySQL tự cài; hãy dùng trực tiếp Master user của RDS (ví dụ `admin`) hoặc cấp quyền hợp lệ trên RDS. |
| **Amazon S3 Bucket (`aws s3 cp` $\rightarrow$ `Backup file .sql`)** | [backup_mysql.sh](file:///c:/Users/ASUS/Desktop/cloud_mysql_dbaas/backup_mysql.sh) | **Đã cập nhật phù hợp.** Script hỗ trợ biến `S3_BUCKET_NAME`, tự lọc bỏ các schema hệ thống của RDS (`rdsadmin`, `mysql`, `sys`, `performance_schema`, `information_schema`) để `mysqldump` không bị lỗi quyền, xuất file `.sql` và chạy `aws s3 cp` lên S3 Bucket bằng IAM Role của EC2. |

---

## PHẦN 2: HƯỚNG DẪN CÀI ĐẶT TỪNG THÀNH PHẦN THEO `aws.png`

Trình tự cài đặt chuẩn để tránh phụ thuộc chéo:
1. **VPC `10.0.0.0/16` & Subnets (2 AZs) + Security Groups**
2. **Amazon S3 Bucket** (ngoài VPC)
3. **IAM Role** cho EC2
4. **Amazon RDS MySQL** (Private DB Subnets - Port `3306`)
5. **EC2 (FE + BE API)** (Public Subnet + Elastic IP + IAM Role)
6. **Application Load Balancer** (Public Subnets - 2 AZs, `Forward 80`)
7. **Kiểm tra toàn bộ luồng `Customer / Admin` $\rightarrow$ `ALB` $\rightarrow$ `EC2` $\rightarrow$ `RDS` & `S3`**

---

### BƯỚC 1: TẠO VPC `10.0.0.0/16`, SUBNETS (2 AZs) VÀ SECURITY GROUPS

#### 1.1. Tạo VPC và Subnets
1. Mở AWS Console $\rightarrow$ **VPC** $\rightarrow$ **Create VPC**.
2. Chọn **VPC and more**:
   * **Name tag auto-generation:** `dbaas`
   * **IPv4 CIDR block:** `10.0.0.0/16`
   * **Number of Availability Zones (AZs):** `2` (ví dụ `ap-southeast-1a` và `ap-southeast-1b`)
   * **Number of public subnets:** `2` (đặt **Application LB** và **EC2**)
   * **Number of private subnets:** `2` (đặt **Amazon RDS**)
   * **NAT gateways:** `None` (vì EC2 nằm trong Public Subnet có Elastic IP nên đi ra Internet/S3 trực tiếp được, không tốn phí NAT Gateway)
   * **VPC endpoints:** `None` (hoặc chọn `S3 Gateway` nếu muốn traffic `aws s3 cp` đi nội bộ AWS)
3. Bấm **Create VPC**.

#### 1.2. Tạo 3 Security Groups (SGs)
Vào **VPC $\rightarrow$ Security Groups $\rightarrow$ Create security group** (chọn VPC `dbaas-vpc`):

1. **`sg-alb`** (Gắn cho **Application LB**):
   * **Inbound rules:**
     * `HTTP` (TCP `80`) từ `0.0.0.0/0`
     * `HTTPS` (TCP `443`) từ `0.0.0.0/0`
   * **Outbound rules:** All traffic (`0.0.0.0/0`).

2. **`sg-ec2-app`** (Gắn cho **EC2 FE + BE API**):
   * **Inbound rules:**
     * `HTTP` (TCP `80`) từ Source: **`sg-alb`** (nhận `Forward 80` từ Load Balancer)
     * `SSH` (TCP `22`) từ Source: `My IP` (để bạn SSH vào cài đặt)
   * **Outbound rules:** All traffic (`0.0.0.0/0`) để kết nối RDS (`3306`) và S3 (`443`).

3. **`sg-rds-mysql`** (Gắn cho **Amazon RDS**):
   * **Inbound rules:**
     * `MySQL/Aurora` (TCP `3306`) từ Source: **`sg-ec2-app`** (chỉ EC2 mới gọi được vào RDS)
   * **Outbound rules:** Mặc định.

---

### BƯỚC 2: TẠO AMAZON S3 BUCKET (LƯU `Backup file .sql`)

1. Mở **S3 $\rightarrow$ Create bucket**.
2. **Bucket name:** `cloud-dbaas-backups-<ten-cua-ban>` (tên phải là duy nhất toàn cầu).
3. **AWS Region:** Chọn cùng Region với VPC (ví dụ `ap-southeast-1`).
4. **Block Public Access:** Giữ nguyên tích chọn **Block all public access**.
5. **Bucket Versioning:** Chọn **Enable** (tùy chọn, nên bật để chống ghi đè).
6. Bấm **Create bucket**.

---

### BƯỚC 3: TẠO IAM ROLE CHO EC2 (`aws s3 cp`)

1. Mở **IAM $\rightarrow$ Roles $\rightarrow$ Create role**.
2. **Trusted entity type:** `AWS service` $\rightarrow$ **Use case:** `EC2` $\rightarrow$ Bấm **Next**.
3. Ở bước **Add permissions**, bấm **Create policy** (mở tab mới) $\rightarrow$ chọn tab **JSON** và dán:
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": [
           "s3:PutObject",
           "s3:GetObject",
           "s3:ListBucket"
         ],
         "Resource": [
           "arn:aws:s3:::cloud-dbaas-backups-<ten-cua-ban>",
           "arn:aws:s3:::cloud-dbaas-backups-<ten-cua-ban>/*"
         ]
       }
     ]
   }
   ```
4. Đặt tên policy là `DBaaS-S3-Backup-Policy` $\rightarrow$ **Create policy**.
5. Quay lại tab tạo Role, bấm làm mới, tích chọn `DBaaS-S3-Backup-Policy` $\rightarrow$ **Next**.
6. **Role name:** `EC2-DBaaS-S3-Role` $\rightarrow$ **Create role**.

---

### BƯỚC 4: TẠO AMAZON RDS MYSQL (PRIVATE DB SUBNETS - PORT 3306)

#### 4.1. Tạo DB Subnet Group
1. Mở **RDS $\rightarrow$ Subnet groups $\rightarrow$ Create DB subnet group**.
2. **Name:** `dbaas-private-db-subnets`.
3. **VPC:** Chọn `dbaas-vpc`.
4. **Availability Zones & Subnets:** Chọn cả 2 AZs và chọn đúng **2 Private Subnets** (`10.0.128.0/20`, `10.0.144.0/20` hoặc dải private tương ứng).
5. Bấm **Create**.

#### 4.2. Khởi tạo RDS MySQL Instance
1. Vào **RDS $\rightarrow$ Databases $\rightarrow$ Create database**.
2. **Creation method:** `Standard create`.
3. **Engine type:** `MySQL` (phiên bản `MySQL 8.0.x`).
4. **Templates:** `Free tier` (nếu thử nghiệm) hoặc `Dev/Test` / `Production`.
5. **Settings:**
   * **DB instance identifier:** `dbaas-mysql-rds`
   * **Master username:** `admin`
   * **Master password:** Đặt mật khẩu mạnh (ghi nhớ để điền vào `.env`).
6. **Connectivity:**
   * **VPC:** `dbaas-vpc`
   * **DB subnet group:** `dbaas-private-db-subnets`
   * **Public access:** `No`
   * **VPC security group:** Choose existing $\rightarrow$ Chọn **`sg-rds-mysql`** (bỏ `default`).
   * **Database port:** `3306`.
7. Bấm **Create database** và đợi trạng thái chuyển sang **Available**.
8. Vào chi tiết instance `dbaas-mysql-rds`, copy **Endpoint** (dạng `dbaas-mysql-rds.xxxxxxxx.ap-southeast-1.rds.amazonaws.com`).

---

### BƯỚC 5: CÀI ĐẶT EC2 (`FE + BE API` + ELASTIC IP + IAM ROLE)

#### 5.1. Khởi tạo EC2 Instance
1. Mở **EC2 $\rightarrow$ Instances $\rightarrow$ Launch instances**.
2. **Name:** `EC2-DBaaS-App`
3. **AMI:** `Ubuntu Server 22.04 LTS` (hoặc `24.04 LTS`).
4. **Instance type:** `t3.micro` hoặc `t3.small`.
5. **Key pair (login):**
   * Bấm **Create new key pair** (hoặc chọn key có sẵn):
     * **Key pair name:** `dbaas-ec2-key`
     * **Key pair type:** `RSA`
     * **Private key file format:** Chọn **`.pem`** (dùng cho SSH và WinSCP; nếu dùng WinSCP bản mới khi trỏ tới file `.pem`, WinSCP sẽ tự hỗ trợ chuyển sang `.ppk` nếu cần).
   * Tải file `dbaas-ec2-key.pem` về máy và giữ cẩn thận.
6. **Network settings:**
   * **VPC:** `dbaas-vpc`
   * **Subnet:** Chọn 1 trong 2 **Public Subnets** (AZ 1).
   * **Auto-assign public IP:** `Enable`
   * **Firewall (security groups):** Select existing $\rightarrow$ **`sg-ec2-app`**.
7. **Advanced details:**
   * **IAM instance profile:** Chọn **`EC2-DBaaS-S3-Role`**.
8. Bấm **Launch instance**.

#### 5.2. Cấp phát và gắn Elastic IP cho EC2
1. Vào **EC2 $\rightarrow$ Elastic IPs $\rightarrow$ Allocate Elastic IP address** $\rightarrow$ **Allocate**.
2. Chọn Elastic IP vừa tạo $\rightarrow$ **Actions $\rightarrow$ Associate Elastic IP address**.
3. **Resource type:** `Instance` $\rightarrow$ Chọn `EC2-DBaaS-App` $\rightarrow$ **Associate**.

#### 5.3. Upload mã nguồn (Backend + Frontend) lên EC2 bằng WinSCP
Vì bạn dùng **WinSCP** trên Windows để tải thư mục dự án lên EC2:
1. Mở **WinSCP** $\rightarrow$ Tạo phiên kết nối mới (**New Session**):
   * **File protocol:** `SFTP`
   * **Host name:** `<ELASTIC_IP_EC2>`
   * **Port number:** `22`
   * **User name:** `ubuntu`
   * Bấm **Advanced...** $\rightarrow$ **SSH $\rightarrow$ Authentication** $\rightarrow$ mục **Private key file** chọn file `dbaas-ec2-key.pem` (nếu WinSCP hỏi *"Do you want to convert this OpenSSH private key to PuTTY format?"*, bấm **OK** để lưu thành `dbaas-ec2-key.ppk`).
   * Bấm **Login** (chọn **Yes** khi hỏi xác nhận Host key lần đầu).
2. Ở khung bên phải (EC2), mở đường dẫn `/home/ubuntu`.
3. Ở khung bên trái (máy Windows), chọn thư mục `cloud_mysql_dbaas` (hoặc tạo thư mục `/home/ubuntu/cloud_mysql_dbaas` rồi kéo thả các thành phần: `app/`, `database/`, `run.py`, `requirements.txt`, `.env.example`, `backup_mysql.sh` vào đó).
   * *Lưu ý quan trọng:* **Không upload** thư mục `.venv` và `__pycache__` từ Windows lên EC2 vì `.venv` của Windows không chạy được trên Ubuntu Linux.

#### 5.4. SSH vào EC2 để cài đặt môi trường và chạy ứng dụng
SSH vào EC2 bằng chính Key Pair vừa tạo:
```bash
ssh -i "dbaas-ec2-key.pem" ubuntu@<ELASTIC_IP_EC2>
```

1. **Cài các gói cần thiết (Python, Nginx, MySQL Client, AWS CLI):**
   ```bash
   sudo apt update && sudo apt upgrade -y
   sudo apt install -y python3-pip python3-venv nginx mysql-client awscli
   ```

2. **Tạo môi trường ảo `.venv` trên Ubuntu và cài đặt thư viện Python:**
   ```bash
   cd /home/ubuntu/cloud_mysql_dbaas
   python3 -m venv .venv
   source .venv/bin/activate
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

3. **Tạo file `.env` kết nối tới Amazon RDS & S3 Bucket:**
   ```bash
   cp /home/ubuntu/cloud_mysql_dbaas/.env.example /home/ubuntu/cloud_mysql_dbaas/.env
   nano /home/ubuntu/cloud_mysql_dbaas/.env
   ```
   Điền nội dung sau (thay `<RDS_ENDPOINT>`, `<MAT_KHAU_RDS>`, `<ALB_DNS_HOAC_ELASTIC_IP>`, `<ten-cua-ban>`):
   ```env
   FLASK_ENV=production
   SECRET_KEY=thay_bang_chuoi_bi_mat_ngau_nhien_dai_it_nhat_32_ky_tu

   # Amazon RDS MySQL (cổng 3306)
   MYSQL_HOST=<RDS_ENDPOINT>
   MYSQL_PORT=3306
   MYSQL_USER=admin
   MYSQL_PASSWORD=<MAT_KHAU_RDS>
   SYSTEM_DB_NAME=cloud_dbaas_system

   # App Server (EC2)
   APP_HOST=0.0.0.0
   APP_PORT=5000
   APP_PUBLIC_IP=<ALB_DNS_HOAC_ELASTIC_IP>

   # S3 Bucket dùng cho backup_mysql.sh
   S3_BUCKET_NAME=cloud-dbaas-backups-<ten-cua-ban>
   AWS_DEFAULT_REGION=ap-southeast-1

   LOG_LEVEL=INFO
   ```

4. **Nạp Schema và tài khoản Admin mặc định vào Amazon RDS:**
   ```bash
   cd /home/ubuntu/cloud_mysql_dbaas
   mysql -h <RDS_ENDPOINT> -u admin -p'<MAT_KHAU_RDS>' < database/schema.sql
   mysql -h <RDS_ENDPOINT> -u admin -p'<MAT_KHAU_RDS>' cloud_dbaas_system < database/seed.sql
   ```
   *(Tài khoản Admin mặc định sau khi nạp `seed.sql`: `admin@dbaas.local` / `Admin@123`).*

5. **Cấu hình Systemd chạy Gunicorn (cổng `5000`):**
   ```bash
   sudo nano /etc/systemd/system/cloud_dbaas.service
   ```
   Dán nội dung:
   ```ini
   [Unit]
   Description=Cloud MySQL DBaaS Gunicorn Service
   After=network.target

   [Service]
   User=ubuntu
   WorkingDirectory=/home/ubuntu/cloud_mysql_dbaas
   Environment="PATH=/home/ubuntu/cloud_mysql_dbaas/.venv/bin"
   ExecStart=/home/ubuntu/cloud_mysql_dbaas/.venv/bin/gunicorn --workers 3 --bind 127.0.0.1:5000 run:app
   Restart=always

   [Install]
   WantedBy=multi-user.target
   ```
   Kích hoạt service:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now cloud_dbaas
   sudo systemctl status cloud_dbaas
   ```

6. **Cấu hình Nginx lắng nghe cổng `80` (nhận `Forward 80` từ Application LB):**
   ```bash
   sudo nano /etc/nginx/sites-available/cloud_dbaas
   ```
   Dán nội dung:
   ```nginx
   server {
       listen 80;
       server_name _;

       location / {
           proxy_pass http://127.0.0.1:5000;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;
       }
   }
   ```
   Kích hoạt cấu hình Nginx:
   ```bash
   sudo rm -f /etc/nginx/sites-enabled/default
   sudo ln -s /etc/nginx/sites-available/cloud_dbaas /etc/nginx/sites-enabled/
   sudo nginx -t
   sudo systemctl restart nginx
   ```

7. **Cài đặt tự động sao lưu `.sql` đẩy lên S3 (`aws s3 cp`):**
   ```bash
   sudo mkdir -p /var/backups/mysql_dbaas
   sudo chown -R ubuntu:ubuntu /var/backups/mysql_dbaas
   chmod +x /home/ubuntu/cloud_mysql_dbaas/backup_mysql.sh

   # Chạy thử ngay để kiểm tra file .sql xuất hiện trên S3 Bucket
   /home/ubuntu/cloud_mysql_dbaas/backup_mysql.sh
   ```
   Cài lịch chạy tự động lúc 02:00 sáng mỗi ngày:
   ```bash
   crontab -e
   ```
   Thêm dòng:
   ```text
   0 2 * * * /bin/bash /home/ubuntu/cloud_mysql_dbaas/backup_mysql.sh >> /home/ubuntu/cloud_mysql_dbaas/backup.log 2>&1
   ```

---

### BƯỚC 6: TẠO APPLICATION LOAD BALANCER (`Forward 80` TỚI EC2)

#### 6.1. Tạo Target Group
1. Mở **EC2 $\rightarrow$ Target Groups $\rightarrow$ Create target group**.
2. **Target type:** `Instances`.
3. **Target group name:** `tg-dbaas-ec2-80`.
4. **Protocol:** `HTTP` | **Port:** `80` (vì Nginx trên EC2 đang nghe cổng `80`).
5. **VPC:** `dbaas-vpc`.
6. **Health checks:**
   * **Protocol:** `HTTP`
   * **Health check path:** `/health`
7. Bấm **Next** $\rightarrow$ Tích chọn `EC2-DBaaS-App` $\rightarrow$ **Include as pending below** $\rightarrow$ **Create target group**.

#### 6.2. Tạo Application Load Balancer
1. Mở **EC2 $\rightarrow$ Load Balancers $\rightarrow$ Create load balancer** $\rightarrow$ Chọn **Application Load Balancer**.
2. **Name:** `alb-dbaas-router`
3. **Scheme:** `Internet-facing`
4. **Network mapping:**
   * **VPC:** `dbaas-vpc`
   * **Mappings:** Chọn cả **2 AZs** và chọn đúng **2 Public Subnets**.
5. **Security groups:** Chọn **`sg-alb`** (bỏ `default`).
6. **Listeners and routing:**
   * **Listener HTTP (80):** Forward to **`tg-dbaas-ec2-80`**.
   * *(Nếu có tên miền và chứng chỉ SSL trên ACM)*: Thêm **Listener HTTPS (443)** $\rightarrow$ chọn chứng chỉ ACM $\rightarrow$ Forward to **`tg-dbaas-ec2-80`** (và chuyển HTTP 80 sang Redirect 443).
7. Bấm **Create load balancer**.

---

### BƯỚC 7: KIỂM TRA VẬN HÀNH TOÀN HỆ THỐNG

1. **Kiểm tra Health Check qua ALB DNS:**
   Mở trình duyệt hoặc `curl` tới `http://<ALB_DNS_NAME>/health`:
   ```json
   {
     "app": "Cloud MySQL DBaaS Portal",
     "mysql_control_plane": "UP",
     "mysql_data_plane": "UP",
     "status": "UP"
   }
   ```
2. **Kiểm tra luồng Customer & Admin:**
   * Truy cập `http://<ALB_DNS_NAME>` (hoặc `https://<TEN_MIEN>` nếu đã gắn HTTPS 443).
   * Đăng nhập Admin với `admin@dbaas.local` / `Admin@123`.
   * Thử tạo 1 tài khoản Customer và cấp phát 1 database mới để xác nhận EC2 tạo database thành công trên Amazon RDS qua cổng `3306`.
3. **Kiểm tra Backup trên Amazon S3 Bucket:**
   * Vào **S3 $\rightarrow$ `cloud-dbaas-backups-<ten-cua-ban>` $\rightarrow$ thư mục `backups/`** để xác nhận file `mysql_backup_*.sql` đã được tải lên thành công.
