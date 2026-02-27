#!/bin/bash
# UltraEvolve database backup script

set -e

BACKUP_DIR="./backups"
RETENTION_DAYS=7
DATE=$(date +%Y%m%d_%H%M%S)

mkdir -p "$BACKUP_DIR"

if [ -n "$DATABASE_URL" ]; then
  echo "Starting database backup..."
  pg_dump "$DATABASE_URL" --format=custom --file="$BACKUP_DIR/ultraevolve_${DATE}.dump"
  echo "Database backup saved: ultraevolve_${DATE}.dump"
else
  echo "DATABASE_URL not set, skipping database backup."
fi

if [ -d "vectorstore/pkg_knowledge_base" ]; then
  echo "Backing up vectorstore..."
  tar -czf "$BACKUP_DIR/vectorstore_${DATE}.tar.gz" vectorstore/
  echo "Vectorstore backup saved: vectorstore_${DATE}.tar.gz"
fi

echo "Cleaning old backups (> ${RETENTION_DAYS} days)..."
find "$BACKUP_DIR" -name "*.dump" -mtime +$RETENTION_DAYS -delete
find "$BACKUP_DIR" -name "*.tar.gz" -mtime +$RETENTION_DAYS -delete

echo "Backup finished."
ls -lh "$BACKUP_DIR" | tail -n +2
