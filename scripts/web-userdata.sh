#!/bin/bash
set -euxo pipefail

# Fill these values before launching EC2.
RDS_ENDPOINT="YOUR_RDS_ENDPOINT"
DB_PASSWORD="YOUR_RDS_PASSWORD"
EFS_ID="YOUR_EFS_ID"
GITHUB_USERNAME="YOUR_GITHUB_USERNAME"
ROLL_NO="046"
STUDENT_NAME="YOUR_NAME"

DB_NAME="studentdb"
DB_USER="admin"
AWS_REGION="ap-south-1"
APP_DIR="/opt/campusconnect"

dnf update -y
dnf install -y python3 python3-pip git nfs-utils

mkdir -p /mnt/efs
mount -t nfs4 -o nfsvers=4.1 \
"${EFS_ID}.efs.${AWS_REGION}.amazonaws.com:/" /mnt/efs

grep -q '/mnt/efs' /etc/fstab || echo \
"${EFS_ID}.efs.${AWS_REGION}.amazonaws.com:/ /mnt/efs nfs4 defaults,_netdev,nfsvers=4.1 0 0" >> /etc/fstab

git clone -b main "https://github.com/${GITHUB_USERNAME}/aws-campusconnect-2tier-${ROLL_NO}.git" "$APP_DIR"

cd "$APP_DIR/app"
pip3 install -r requirements.txt

cat > /etc/campusconnect.env <<EOF
DB_HOST=${RDS_ENDPOINT}
DB_USER=${DB_USER}
DB_PASSWORD=${DB_PASSWORD}
DB_NAME=${DB_NAME}
EFS_MOUNT=/mnt/efs
EOF

chmod 600 /etc/campusconnect.env

cat > /etc/systemd/system/campusconnect.service <<'EOF'
[Unit]
Description=CampusConnect Flask Application
After=network.target

[Service]
WorkingDirectory=/opt/campusconnect/app
EnvironmentFile=/etc/campusconnect.env
ExecStart=/usr/local/bin/gunicorn --workers 2 --bind 0.0.0.0:80 app:app
Restart=always

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable campusconnect
systemctl start campusconnect
