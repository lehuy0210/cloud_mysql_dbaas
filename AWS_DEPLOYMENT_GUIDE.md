# HƯỚNG DẪN TRIỂN KHAI CLOUD MySQL DBaaS LÊN AWS (1 TÀI KHOẢN)

Làm lần lượt từ trên xuống, **không nhảy bước**. Mỗi bước có phần **✅ Kiểm tra**: chỉ làm bước tiếp theo khi phần kiểm tra đã đúng.

> 📘 **Nếu dùng AWS Academy Learner Lab**: đọc thêm các ô có biểu tượng 📘. Những ô này chỉ ra chỗ phải làm khác với tài khoản AWS cá nhân.

---

## 0. TỔNG QUAN

### Kiến trúc

```
Customer / Admin
      │ HTTP 80
      ▼
Internet Gateway
      │
┌──── VPC dbaas-vpc 10.0.0.0/16 ─────────────────────────────────────────┐
│   AZ A                                AZ B                              │
│  ┌ Public subnet ────────────┐      ┌ Public subnet ─────────────┐     │
│  │   Application Load Balancer (trải cả 2 AZ) — alb-sg            │     │
│  │        │ :80                                                    │     │
│  │   EC2 (Nginx+Gunicorn+Flask)│      │ (trống)                    │     │
│  │   ec2-app-sg, Elastic IP    │      │                            │     │
│  └────────┼───────────────────┘      └────────────────────────────┘     │
│  ┌ Private subnet ┼──────────┐      ┌ Private subnet ────────────┐     │
│  │   RDS MySQL 8.0 :3306      │      │ (trống, bắt buộc cho RDS)  │     │
│  │   rds-mysql-sg             │      │                            │     │
│  └────────────────────────────┘      └────────────────────────────┘     │
└─────────────────────────────────────────────────────────────────────────┘
      EC2 ──(aws s3 cp, quyền từ IAM Role)──► S3 Bucket (backup .sql)
```

| Thành phần | Vai trò |
| :--- | :--- |
| **VPC + 2 AZ** | Mạng riêng. ALB và RDS bắt buộc có subnet ở ít nhất 2 AZ. Subnet không tốn tiền |
| **ALB** | Nhận request từ Internet, chuyển vào EC2, kiểm tra `/health` |
| **EC2** | Chạy app Flask (qua Gunicorn) phía sau Nginx |
| **RDS MySQL** | Chứa CSDL hệ thống `cloud_dbaas_system` và các database của khách. Nằm trong private subnet, không public |
| **S3** | Lưu file backup `.sql.gz` mỗi đêm |
| **IAM Role** | Cho EC2 quyền ghi vào S3 mà không cần access key |

### Thứ tự làm (khoảng 1,5–2 giờ)

1. Chọn Region, đặt cảnh báo chi phí
2. VPC
3. Security Groups (3 cái)
4. S3 Bucket
5. IAM Role cho EC2
6. RDS MySQL
7. EC2 + Elastic IP
8. Cài app lên EC2
9. Cài backup tự động
10. Application Load Balancer
11. Kiểm thử toàn hệ thống

### Bảng ghi thông số (điền dần trong lúc làm)

| Tên | Giá trị | Lấy ở bước |
| :--- | :--- | :--- |
| `REGION` | | 1 |
| `S3_BUCKET_NAME` | | 4 |
| `RDS_ENDPOINT` | | 6 |
| `RDS_PASSWORD` | | 6 |
| `ELASTIC_IP_EC2` | | 7 |
| `ALB_DNS_NAME` | | 10 |

---

## BƯỚC 1: CHỌN REGION VÀ ĐẶT CẢNH BÁO CHI PHÍ

1. Đăng nhập AWS Console. Ở **góc trên bên phải**, chọn Region:
   * Tài khoản cá nhân: **Asia Pacific (Singapore) `ap-southeast-1`**.
   * 📘 Learner Lab: **US East (N. Virginia) `us-east-1`**, vì Learner Lab thường chỉ cho dùng `us-east-1` hoặc `us-west-2`.
2. **Tất cả các bước sau phải làm trong cùng Region này.** Trước khi tạo bất cứ thứ gì, nhìn lại góc trên bên phải để chắc chắn mình chưa bị đổi region.
3. Đặt cảnh báo chi phí (chỉ với tài khoản cá nhân): tìm **Budgets** → **Create budget** → **Use a template** → **Zero spend budget** hoặc **Monthly cost budget** 5 USD → nhập email → **Create budget**.

> 📘 Learner Lab: bỏ qua mục 3. Theo dõi credit còn lại ở trang Learner Lab.

---

## BƯỚC 2: TẠO VPC

1. Tìm **VPC** → **Create VPC** → chọn **VPC and more**.
2. Điền:

   | Mục | Giá trị |
   | :--- | :--- |
   | Name tag auto-generation | `dbaas` |
   | IPv4 CIDR block | `10.0.0.0/16` |
   | IPv6 CIDR block | No IPv6 CIDR block |
   | Tenancy | Default |
   | Number of Availability Zones (AZs) | `2` |
   | Number of public subnets | `2` |
   | Number of private subnets | `2` |
   | NAT gateways | **None** (NAT tốn khoảng 30 USD/tháng và ở đây không cần) |
   | VPC endpoints | **S3 Gateway** (miễn phí, giúp backup đi đường nội bộ tới S3) |
   | Enable DNS hostnames / resolution | Tích cả hai |

3. Bấm **Create VPC**, đợi tất cả các dòng chuyển xanh.

**✅ Kiểm tra:** vào **Your VPCs** → chọn `dbaas-vpc` → tab **Resource map**. Phải thấy **4 subnet** (2 public, 2 private), **1 Internet Gateway** và **1 S3 endpoint**.

---

## BƯỚC 3: TẠO 3 SECURITY GROUPS

Security Group (SG) là tường lửa. Phải tạo **đúng thứ tự** dưới đây, vì SG sau tham chiếu tới SG trước.

Vào **VPC** → **Security groups** → **Create security group**. Với cả 3 SG, ô **VPC** đều chọn **`dbaas-vpc`** (đừng để `default`).

> Tên SG **không được bắt đầu bằng `sg-`**, vì AWS dành tiền tố này cho ID tự sinh (ví dụ `sg-0abc123...`). Vì vậy trong guide này tên SG đều kết thúc bằng `-sg`.

### 3.1. `alb-sg` (cho Load Balancer)
* **Security group name:** `alb-sg` | **Description:** `ALB from internet`
* **Inbound rules:**

  | Type | Source |
  | :--- | :--- |
  | HTTP (80) | Anywhere-IPv4 `0.0.0.0/0` |
  | HTTPS (443) | Anywhere-IPv4 `0.0.0.0/0` |

* **Outbound:** giữ mặc định (All traffic).

### 3.2. `ec2-app-sg` (cho EC2)
* **Name:** `ec2-app-sg` | **Description:** `App server`
* **Inbound rules:**

  | Type | Source |
  | :--- | :--- |
  | HTTP (80) | Custom → gõ `alb-sg` rồi chọn SG đó |
  | SSH (22) | **My IP** |

* **Outbound:** giữ mặc định.

> Nếu thành viên khác cũng cần SSH vào, thêm một dòng SSH (22) với IP của người đó. IP nhà mạng có thể đổi; nếu tự nhiên không SSH được nữa thì sửa lại dòng này.

### 3.3. `rds-mysql-sg` (cho RDS)
* **Name:** `rds-mysql-sg` | **Description:** `MySQL from app only`
* **Inbound rules:**

  | Type | Source |
  | :--- | :--- |
  | MYSQL/Aurora (3306) | Custom → gõ `ec2-app-sg` rồi chọn SG đó |

* **Outbound:** giữ mặc định.

**✅ Kiểm tra:** danh sách Security groups có đủ 3 SG, cùng VPC `dbaas-vpc`. `ec2-app-sg` cho phép port 80 từ `sg-xxxx (alb-sg)`. `rds-mysql-sg` cho phép port 3306 từ `sg-xxxx (ec2-app-sg)`.

---

## BƯỚC 4: TẠO S3 BUCKET

1. Tìm **S3** → **Create bucket**.
2. Điền:
   * **Bucket type:** General purpose
   * **Bucket name:** `cloud-dbaas-backups-<tên-nhóm>-<số-ngẫu-nhiên>`, ví dụ `cloud-dbaas-backups-nhom3-8241`. Tên phải là duy nhất trên toàn thế giới, chỉ dùng chữ thường, số và dấu `-`.
   * **Object Ownership:** ACLs disabled
   * **Block all public access:** **giữ tích**
   * **Bucket Versioning:** Enable
   * **Default encryption:** giữ mặc định
3. Bấm **Create bucket**. Ghi tên bucket vào bảng thông số.

**✅ Kiểm tra:** bucket hiện trong danh sách, cột **AWS Region** trùng region đã chọn ở Bước 1.

---

## BƯỚC 5: TẠO IAM ROLE CHO EC2 (QUYỀN GHI S3)

> 📘 **Learner Lab: bỏ qua cả bước này.** Learner Lab không cho tạo IAM Role. Ở Bước 7 bạn sẽ chọn role có sẵn là **`LabInstanceProfile`**.

1. Tìm **IAM** → **Policies** → **Create policy** → tab **JSON**, xóa hết rồi dán đoạn dưới. **Thay `TEN_BUCKET` bằng tên bucket ở Bước 4** (sửa cả 2 chỗ):

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": ["s3:ListBucket"],
         "Resource": "arn:aws:s3:::TEN_BUCKET"
       },
       {
         "Effect": "Allow",
         "Action": ["s3:PutObject", "s3:GetObject"],
         "Resource": "arn:aws:s3:::TEN_BUCKET/*"
       }
     ]
   }
   ```

2. **Next** → **Policy name:** `DBaaS-S3-Backup-Policy` → **Create policy**.
3. Vào **IAM** → **Roles** → **Create role**:
   * **Trusted entity type:** AWS service | **Use case:** **EC2** → **Next**
   * Tìm và tích `DBaaS-S3-Backup-Policy` → **Next**
   * **Role name:** `EC2-DBaaS-S3-Role` → **Create role**

**✅ Kiểm tra:** mở role `EC2-DBaaS-S3-Role`, tab **Permissions** có `DBaaS-S3-Backup-Policy`.

---

## BƯỚC 6: TẠO RDS MySQL

### 6.1. Tạo DB Subnet Group
1. Tìm **RDS** → menu trái **Subnet groups** → **Create DB subnet group**.
2. Điền:
   * **Name:** `dbaas-private-db-subnets` | **Description:** `Private subnets for RDS`
   * **VPC:** `dbaas-vpc`
   * **Availability Zones:** chọn **cả 2 AZ**.
   * **Subnets:** chỉ chọn **2 private subnet**. Tên private subnet có chữ `private`, ví dụ `dbaas-subnet-private1-...` và `dbaas-subnet-private2-...`. Nếu ô chọn chỉ hiện dải IP, xem tên subnet tương ứng ở **VPC → Subnets**.
3. Bấm **Create**.

### 6.2. Tạo RDS instance
1. **RDS** → **Databases** → **Create database**.
2. Điền theo bảng. Mục nào không có trong bảng thì giữ mặc định.

   | Mục | Giá trị |
   | :--- | :--- |
   | Choose a database creation method | **Full configuration** (bản cũ gọi là Standard create) |
   | Engine type | **MySQL** |
   | Engine version | MySQL 8.0.x (bản mới nhất của 8.0) |
   | Templates | **Free tier** (nếu không có thì chọn **Dev/Test**) |
   | Availability and durability | **Single-AZ DB instance** |
   | DB instance identifier | `dbaas-mysql-rds` |
   | Master username | `admin` |
   | Credentials management | **Self managed** |
   | Master password | Tự đặt, **chỉ dùng chữ và số**, từ 12 ký tự trở lên. Ghi vào bảng thông số |
   | DB instance class | `db.t3.micro` hoặc `db.t4g.micro` |
   | Storage | gp2 hoặc gp3, **20 GiB**; **bỏ tích** Enable storage autoscaling |
   | Compute resource | **Don't connect to an EC2 compute resource** |
   | VPC | `dbaas-vpc` |
   | DB subnet group | `dbaas-private-db-subnets` |
   | Public access | **No** |
   | VPC security group | **Choose existing** → chọn `rds-mysql-sg`, **bỏ** `default` |
   | Availability Zone | No preference |
   | Database port | `3306` |
   | Database authentication | Password authentication |
   | Monitoring | **Bỏ tích** Enhanced Monitoring (📘 Learner Lab bắt buộc bỏ, vì nó cần tạo IAM role) |
   | Additional configuration → Initial database name | **Để trống** (app tự tạo) |
   | Backup retention period | 1–7 ngày |

   > Mật khẩu chỉ dùng chữ và số để tránh lỗi khi script backup đọc file `.env`. Các ký tự như `$`, dấu cách, dấu nháy có thể bị hiểu sai.

3. Bấm **Create database**. Đợi khoảng 5–15 phút để trạng thái chuyển sang **Available**.
4. Nếu AWS hiện popup gợi ý add-on hoặc tính năng trả phí, bấm **Close**.
5. Bấm vào `dbaas-mysql-rds` → tab **Connectivity & security** → copy **Endpoint** (dạng `dbaas-mysql-rds.xxxxxxxx.<region>.rds.amazonaws.com`) vào bảng thông số.

**✅ Kiểm tra:** Status **Available**, **Publicly accessible: No**, VPC security groups là `rds-mysql-sg`.

---

## BƯỚC 7: TẠO EC2 + ELASTIC IP

### 7.1. Launch instance
**EC2** → **Instances** → **Launch instances**:

| Mục | Giá trị |
| :--- | :--- |
| Name | `EC2-DBaaS-App` |
| AMI | Tab **Quickstart** → **Ubuntu Server 24.04 LTS (HVM), SSD Volume Type**, 64-bit (x86), có nhãn **Free tier eligible**. Không chọn bản có chữ "with SQL Server", "Pro"... (tốn phí bản quyền), và không chọn bản quá mới như 26.04 |
| Instance type | `t3.micro` (hoặc `t2.micro` nếu chỉ loại đó có nhãn Free tier eligible) |
| Key pair | **Create new key pair** → name `dbaas-ec2-key`, type **RSA**, format **.pem** → tải file về và giữ cẩn thận |
| Network settings → **Edit** | |
| · VPC | `dbaas-vpc` |
| · Subnet | **public subnet thứ nhất** (`dbaas-subnet-public1-...`) |
| · Auto-assign public IP | **Enable** |
| · Firewall | **Select existing security group** → `ec2-app-sg` |
| Configure storage | **20 GiB** gp3 |
| Advanced details → IAM instance profile | `EC2-DBaaS-S3-Role` (📘 Learner Lab: chọn **`LabInstanceProfile`**) |

> 📘 Learner Lab: thay vì tạo key mới, có thể chọn key pair **`vockey`**. File key tải ở trang Learner Lab: **AWS Details** → **Download PEM**.

Bấm **Launch instance**.

### 7.2. Gắn Elastic IP (IP cố định)
1. **EC2** → **Elastic IPs** → **Allocate Elastic IP address** → **Allocate**.
2. Chọn IP vừa tạo → **Actions** → **Associate Elastic IP address** → Resource type **Instance** → chọn `EC2-DBaaS-App` → **Associate**.
3. Ghi IP này vào bảng thông số (`ELASTIC_IP_EC2`).

**✅ Kiểm tra:** instance ở trạng thái **Running**, **Status check 2/2 passed**. Cột **Public IPv4** trùng Elastic IP. Tab **Security** → **IAM Role** hiện đúng role.

---

## BƯỚC 8: CÀI APP LÊN EC2

### 8.1. SSH vào EC2 (từ Windows)
Mở **PowerShell** ở thư mục chứa file `.pem`.

Lần đầu tiên, khóa quyền file key (nếu không, SSH sẽ báo lỗi `UNPROTECTED PRIVATE KEY FILE`):
```powershell
icacls .\dbaas-ec2-key.pem /inheritance:r
icacls .\dbaas-ec2-key.pem /grant:r "$($env:USERNAME):(R)"
```

SSH vào máy:
```powershell
ssh -i .\dbaas-ec2-key.pem ubuntu@<ELASTIC_IP_EC2>
```
Gõ `yes` khi được hỏi lần đầu. Khi dấu nhắc chuyển thành `ubuntu@ip-10-0-...:~$` là đã vào được EC2.

**Từ đây đến hết Bước 9, mọi lệnh đều gõ trong cửa sổ SSH này.**

### 8.2. Cài phần mềm cần thiết
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3-pip python3-venv nginx mysql-client git
sudo snap install aws-cli --classic
```
Nếu hiện màn hình tím hỏi restart service, nhấn **Enter**.

> Từ Ubuntu 24.04, AWS CLI không còn trong `apt` nên phải cài bằng `snap`. Kiểm tra bằng `aws --version`.

### 8.3. Tải code từ GitHub
```bash
cd /home/ubuntu
git clone https://github.com/lehuy0210/cloud_mysql_dbaas.git
cd cloud_mysql_dbaas
ls
```
Kết quả `ls` phải có: `app`, `run.py`, `requirements.txt`, `.env.example` (file ẩn, xem bằng `ls -a`), `backup_mysql.sh`.

> Nếu repo để **private**, GitHub sẽ hỏi username/password. Ô password phải nhập **Personal Access Token** (GitHub → Settings → Developer settings → Tokens), không phải mật khẩu GitHub.

### 8.4. Tạo môi trường Python
```bash
cd /home/ubuntu/cloud_mysql_dbaas
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 8.5. Kiểm tra EC2 kết nối được RDS và S3
```bash
mysql -h <RDS_ENDPOINT> -u admin -p -e "SELECT VERSION();"
```
Nhập mật khẩu RDS. Phải in ra phiên bản dạng `8.0.xx`.

```bash
aws s3 ls s3://<S3_BUCKET_NAME> --region <REGION>
```
Phải chạy xong **không báo lỗi**. Bucket đang trống nên không in gì là đúng.

> Lệnh `mysql` bị treo rồi báo timeout: xem lại Bước 3.3 (`rds-mysql-sg` phải cho phép `ec2-app-sg`) và Bước 6 (RDS phải cùng VPC `dbaas-vpc`).
> Lệnh `aws` báo `AccessDenied` hoặc `Unable to locate credentials`: EC2 chưa gắn IAM Role. Vào **EC2** → chọn instance → **Actions** → **Security** → **Modify IAM role** để gắn.

### 8.6. Tạo file `.env`
Tạo một SECRET_KEY ngẫu nhiên:
```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```
Copy chuỗi vừa in ra, rồi mở file:
```bash
cp .env.example .env
nano .env
```
Sửa nội dung thành (thay các giá trị trong `< >`):
```env
FLASK_ENV=production
SECRET_KEY=<chuỗi vừa tạo>

MYSQL_HOST=<RDS_ENDPOINT>
MYSQL_PORT=3306
MYSQL_USER=admin
MYSQL_PASSWORD=<RDS_PASSWORD>
SYSTEM_DB_NAME=cloud_dbaas_system

APP_HOST=0.0.0.0
APP_PORT=5000
APP_PUBLIC_IP=<ELASTIC_IP_EC2>

# ALB + Nginx = 2 proxy, để app ghi đúng IP người dùng vào audit log
TRUSTED_PROXY_COUNT=2

S3_BUCKET_NAME=<S3_BUCKET_NAME>
AWS_DEFAULT_REGION=<REGION>

LOG_LEVEL=INFO
```
Lưu file: **Ctrl+O** → **Enter** → **Ctrl+X**.

Giới hạn người đọc file `.env`, vì nó chứa mật khẩu:
```bash
chmod 600 .env
```

> **Không cần nạp file SQL nào.** Lần chạy đầu tiên, app tự tạo database `cloud_dbaas_system`, các bảng `users`, `user_databases`, `audit_logs` và tài khoản admin mặc định.

### 8.7. Chạy app bằng Gunicorn (systemd)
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
ExecStart=/home/ubuntu/cloud_mysql_dbaas/.venv/bin/gunicorn --workers 3 --timeout 60 --bind 127.0.0.1:5000 run:app
Restart=always

[Install]
WantedBy=multi-user.target
```
Lưu lại, rồi bật service:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now cloud_dbaas
sudo systemctl status cloud_dbaas --no-pager
```
Phải thấy dòng **`active (running)`**.

Kiểm tra app:
```bash
curl http://127.0.0.1:5000/health
```
Kết quả đúng là JSON có **`"status": "UP"`**, và **`"status": "online"`** ở cả `mysql_control_plane` và `mysql_data_plane`.

> Nếu hiện `"status": "DOWN"` (HTTP 503) hoặc `"offline"`: xem lỗi trong log bằng `sudo journalctl -u cloud_dbaas -n 50 --no-pager`. Thường do sai `MYSQL_HOST` hoặc `MYSQL_PASSWORD` trong `.env`. Sửa xong chạy `sudo systemctl restart cloud_dbaas`.

### 8.8. Cấu hình Nginx (cổng 80)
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
        proxy_read_timeout 60s;
    }
}
```
Bật cấu hình:
```bash
sudo rm -f /etc/nginx/sites-enabled/default
sudo ln -s /etc/nginx/sites-available/cloud_dbaas /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
curl http://127.0.0.1/health
```
`nginx -t` phải báo `syntax is ok` và `test is successful`. Lệnh `curl` cuối cùng phải ra JSON giống ở Bước 8.7.

---

## BƯỚC 9: CÀI BACKUP TỰ ĐỘNG LÊN S3

```bash
cd /home/ubuntu/cloud_mysql_dbaas
sudo mkdir -p /var/backups/mysql_dbaas
sudo chown ubuntu:ubuntu /var/backups/mysql_dbaas
chmod +x backup_mysql.sh
bash backup_mysql.sh
```
Kết quả đúng có các dòng `Đã tạo file mysql_backup_...sql.gz`, `Đã tải lên s3://...` và `Hoàn tất.`

> Nếu báo lỗi `$'\r': command not found`: file bị đổi sang định dạng xuống dòng của Windows. Sửa bằng `sed -i 's/\r$//' backup_mysql.sh` rồi chạy lại.

**✅ Kiểm tra:** mở **S3** → bucket → thư mục `backups/` → thấy file `mysql_backup_*.sql.gz`.

Đặt lịch chạy mỗi đêm:
```bash
crontab -e
```
Nếu được hỏi chọn editor, gõ `1` (nano). Thêm dòng sau vào **cuối file**, rồi lưu lại:
```text
0 19 * * * /bin/bash /home/ubuntu/cloud_mysql_dbaas/backup_mysql.sh >> /home/ubuntu/cloud_mysql_dbaas/backup.log 2>&1
```
> EC2 dùng giờ **UTC**. `19:00 UTC` là **02:00 sáng giờ Việt Nam**.

---

## BƯỚC 10: TẠO APPLICATION LOAD BALANCER

### 10.1. Target Group
1. **EC2** → **Target Groups** → **Create target group**.
2. Điền:
   * **Target type:** Instances
   * **Target group name:** `tg-dbaas-ec2-80`
   * **Protocol / Port:** HTTP / `80`
   * **VPC:** `dbaas-vpc`
   * **Health check path:** `/health`
3. **Next** → tích `EC2-DBaaS-App` → **Include as pending below** → **Create target group**.

### 10.2. Load Balancer
1. **EC2** → **Load Balancers** → **Create load balancer** → **Application Load Balancer** → **Create**.
2. Điền:
   * **Name:** `alb-dbaas`
   * **Scheme:** Internet-facing | **IP address type:** IPv4
   * **VPC:** `dbaas-vpc`
   * **Mappings:** tích **cả 2 AZ**. Ở mỗi AZ, chọn **public subnet** (tên có chữ `public`)
   * **Security groups:** chọn `alb-sg`, **bỏ** `default`
   * **Listeners:** HTTP : 80 → Forward to `tg-dbaas-ec2-80`
3. **Create load balancer**. Đợi khoảng 3–5 phút để State chuyển từ `Provisioning` sang **Active**.
4. Copy **DNS name** (dạng `alb-dbaas-xxxx.<region>.elb.amazonaws.com`) vào bảng thông số.

**✅ Kiểm tra:** **Target Groups** → `tg-dbaas-ec2-80` → tab **Targets**: EC2 có Health status **healthy**. Nếu báo `unhealthy`, xem mục Xử lý sự cố.

---

## BƯỚC 11: KIỂM THỬ TOÀN HỆ THỐNG

Làm trên trình duyệt ở máy của bạn:

1. Mở `http://<ALB_DNS_NAME>/health`. Phải thấy JSON với `"status": "UP"`, và `"status": "online"` ở cả 2 mục MySQL.
2. Mở `http://<ALB_DNS_NAME>`. Trang tự chuyển sang trang đăng nhập.
3. **Admin:** đăng nhập bằng **`admin@dbaas.com`** / **`Admin@123`**. Phải thấy trạng thái server, danh sách user và audit log.
4. Đăng xuất, **đăng ký** một tài khoản khách hàng mới, rồi đăng nhập.
5. Tạo database tên `shop_demo` → mở **Explorer**:
   * Thấy sẵn bảng `welcome_notes`.
   * Tab SQL chạy `SELECT * FROM welcome_notes;` và thấy 1 dòng dữ liệu.
   * Tạo thử một bảng, thêm/sửa/xóa một dòng.
6. Đăng nhập lại admin, mở audit log. Phải thấy các thao tác vừa làm.
7. Mở S3, kiểm tra thư mục `backups/` có file backup từ Bước 9.

---

## XỬ LÝ SỰ CỐ

| Triệu chứng | Nguyên nhân thường gặp | Cách xử lý |
| :--- | :--- | :--- |
| SSH báo `Permission denied (publickey)` | Sai user hoặc sai file key | User là `ubuntu`. Dùng đúng file `.pem` đã chọn lúc tạo EC2 |
| SSH bị treo, timeout | IP của bạn đã đổi | Sửa rule SSH trong `ec2-app-sg` về **My IP** |
| `mysql` timeout từ EC2 | SG sai hoặc RDS khác VPC | `rds-mysql-sg` phải cho phép 3306 từ `ec2-app-sg`. RDS phải ở `dbaas-vpc` |
| Trình duyệt báo **502 Bad Gateway** | Gunicorn không chạy | `sudo systemctl status cloud_dbaas`; xem lỗi bằng `sudo journalctl -u cloud_dbaas -n 50 --no-pager` |
| Target **unhealthy** | Nginx chưa chạy, SG chặn port 80, hoặc **app không kết nối được RDS** (`/health` trả 503) | Trên EC2 chạy `curl -i http://127.0.0.1/health`. Nếu ra `503` và `"DOWN"` thì lỗi nằm ở kết nối RDS (xem lại `.env` và `rds-mysql-sg`). Nếu không ra gì, kiểm tra Nginx và `ec2-app-sg` phải có HTTP 80 từ `alb-sg` |
| Trình duyệt quay vòng, không vào được trang | ALB chưa Active hoặc `alb-sg` thiếu port 80 | Đợi ALB **Active**, kiểm tra inbound của `alb-sg` |
| Đăng nhập admin báo sai | Nhập sai email | Email đúng là `admin@dbaas.com` (không phải `.local`) |
| Đăng nhập sai 5 lần thì bị chặn | Tính năng chống dò mật khẩu | Khởi động lại app để xóa bộ đếm: `sudo systemctl restart cloud_dbaas` |
| Backup báo `AccessDenied` | EC2 chưa có quyền ghi S3 | Kiểm tra IAM Role ở Bước 5 và 7. Tên bucket trong policy phải trùng `.env` |
| Sửa `.env` mà không thấy thay đổi | App chưa đọc lại `.env` | `sudo systemctl restart cloud_dbaas` |
| Cập nhật code mới | | `cd ~/cloud_mysql_dbaas && git pull && source .venv/bin/activate && pip install -r requirements.txt && sudo systemctl restart cloud_dbaas` |

> 📘 **Learner Lab:** hết phiên lab thì EC2 bị tắt (và RDS có thể cũng bị tắt). Lần sau: **Start Lab** → vào **RDS** chờ trạng thái **Available** (nếu đang Stopped thì bấm **Start**) → vào **EC2** kiểm tra instance đã **Running** → SSH vào chạy `sudo systemctl restart cloud_dbaas`. Elastic IP vẫn giữ nguyên, không cần sửa gì.

---

## GIỚI HẠN ĐÃ BIẾT (nên nói rõ khi thuyết trình)

* **Chuỗi kết nối hiển thị cho khách** dùng endpoint RDS private, nên **chỉ dùng được bên trong VPC**. Khách thao tác qua web, không kết nối trực tiếp từ máy họ được.
* Khi **sửa kiểu dữ liệu của cột**, giá trị mặc định (DEFAULT) của cột đó bị mất, vì lệnh `MODIFY COLUMN` của MySQL thay toàn bộ định nghĩa cột.
* Hệ thống chỉ có 1 EC2 và 1 RDS (Single-AZ), nên chưa có tính sẵn sàng cao. Hướng mở rộng: Auto Scaling Group và RDS Multi-AZ (các khối nét đứt trên sơ đồ).
* Mật khẩu admin mặc định `Admin@123` được ghi cứng trong code, và giao diện chưa có chức năng đổi mật khẩu.

---

## DỌN DẸP SAU KHI CHẤM (tránh bị trừ tiền)

Xóa theo đúng thứ tự:
1. **EC2 → Load Balancers:** xóa `alb-dbaas`. Sau đó **Target Groups:** xóa `tg-dbaas-ec2-80`.
2. **EC2 → Instances:** Terminate `EC2-DBaaS-App`.
3. **EC2 → Elastic IPs:** **Release** IP. IP không gắn vào máy nào vẫn bị tính tiền.
4. **RDS → Databases:** Delete `dbaas-mysql-rds` (bỏ tích *Create final snapshot*, tích ô xác nhận). Đợi xóa xong rồi xóa **Subnet group**.
5. **S3:** **Empty** bucket rồi **Delete** bucket.
6. **VPC → Your VPCs:** Delete `dbaas-vpc`. AWS sẽ xóa luôn subnet, Internet Gateway, S3 endpoint và Security Groups bên trong.
