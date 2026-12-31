# The Oracle image runs this at each start, before mark-ready.sh.
# This image archives every change log and never deletes one, until the disk is full and Oracle stops. The logs
# are of use only with Oracle's own backup program, which the image does not have. So this turns archiving off.
if sqlplus -s / as sysdba <<< 'SELECT log_mode FROM v$database;' | grep -qx ARCHIVELOG; then
  sqlplus -s / as sysdba <<'SQL'
SHUTDOWN IMMEDIATE
STARTUP MOUNT
ALTER DATABASE NOARCHIVELOG;
ALTER DATABASE OPEN;
ALTER SYSTEM REGISTER;
SQL
fi
