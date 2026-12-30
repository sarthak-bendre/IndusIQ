# The Oracle image runs this after it has applied the administrator password.
# The health check in docker-compose.yml waits for this file.
touch /tmp/indusiq-ready
