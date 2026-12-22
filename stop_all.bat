@echo off
REM Stops the Docker services. Close the API / Worker / Frontend windows manually.
docker compose -f "%~dp0docker-compose.yml" stop
