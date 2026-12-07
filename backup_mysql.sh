#!/usr/bin/env bash
# Sao lưu toàn bộ database khách hàng + CSDL hệ thống trên RDS rồi đẩy lên S3.
# Đọc cấu hình từ file .env nằm cùng thư mục với script.
# Chạy tay:  bash backup_mysql.sh
# Chạy cron: 0 19 * * * /bin/bash /home/ubuntu/cloud_mysql_dbaas/backup_mysql.sh >> /home/ubuntu/cloud_mysql_dbaas/backup.log 2>&1

set -euo pipefail

# Cron chạy với PATH tối giản; thêm thư mục chứa aws (snap trên Ubuntu 24.04) và mysqldump
export PATH="/snap/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${SCRIPT_DIR}/.env"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "[$(date '+%F %T')] LỖI: không tìm thấy ${ENV_FILE}" >&2
  exit 1
fi

# Nạp biến môi trường từ .env (cron không tự nạp)
set -a
# shellcheck disable=SC1090
. "${ENV_FILE}"
set +a

: "${MYSQL_HOST:?Thiếu MYSQL_HOST trong .env}"
: "${MYSQL_USER:?Thiếu MYSQL_USER trong .env}"
: "${MYSQL_PASSWORD:?Thiếu MYSQL_PASSWORD trong .env}"
: "${S3_BUCKET_NAME:?Thiếu S3_BUCKET_NAME trong .env}"
MYSQL_PORT="${MYSQL_PORT:-3306}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/mysql_dbaas}"
LOCAL_RETENTION_DAYS="${LOCAL_RETENTION_DAYS:-7}"

# Truyền mật khẩu qua biến môi trường để không lộ trên dòng lệnh (ps aux)
export MYSQL_PWD="${MYSQL_PASSWORD}"
MYSQL_ARGS=(-h "${MYSQL_HOST}" -P "${MYSQL_PORT}" -u "${MYSQL_USER}")

log() { echo "[$(date '+%F %T')] $*"; }

mkdir -p "${BACKUP_DIR}"

# Bỏ qua schema hệ thống của MySQL/RDS (không có quyền dump hoặc không cần)
DATABASES=$(mysql "${MYSQL_ARGS[@]}" -N -B -e "SHOW DATABASES;" \
  | grep -Ev '^(information_schema|performance_schema|mysql|sys|rdsadmin|innodb|tmp)$' || true)

if [[ -z "${DATABASES}" ]]; then
  log "Không có database nào để sao lưu."
  exit 0
fi

TIMESTAMP=$(date -u '+%Y%m%d_%H%M%S')
BACKUP_FILE="${BACKUP_DIR}/mysql_backup_${TIMESTAMP}.sql.gz"

log "Bắt đầu sao lưu: $(echo "${DATABASES}" | tr '\n' ' ')"

# shellcheck disable=SC2086
mysqldump "${MYSQL_ARGS[@]}" \
  --single-transaction \
  --routines \
  --triggers \
  --set-gtid-purged=OFF \
  --databases ${DATABASES} \
  | gzip > "${BACKUP_FILE}"

log "Đã tạo file $(basename "${BACKUP_FILE}") ($(du -h "${BACKUP_FILE}" | cut -f1))"

aws s3 cp "${BACKUP_FILE}" "s3://${S3_BUCKET_NAME}/backups/$(basename "${BACKUP_FILE}")" --only-show-errors

log "Đã tải lên s3://${S3_BUCKET_NAME}/backups/$(basename "${BACKUP_FILE}")"

# Dọn bản sao lưu cục bộ cũ để không đầy ổ đĩa EC2
find "${BACKUP_DIR}" -name 'mysql_backup_*.sql.gz' -mtime +"${LOCAL_RETENTION_DAYS}" -delete

log "Hoàn tất."
