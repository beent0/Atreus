#!/bin/bash
# =====================================================================
# ZimaOS Auto-Updater Script for Atreus (Git & Local Build Approach)
# =====================================================================
# This script pulls changes from Git, rebuilds the Docker container
# if changes are detected, and cleans up old unused Docker images.
#
# It follows the main branch, so it also installs changes that are not
# released yet. Do not change such a server to the image `latest` until a
# release newer than its checkout is out: main may already have rewritten
# your task lines in a way that an older release cannot read.
#
# Instructions:
# 1. Place this script in your application folder on ZimaOS.
# 2. Make it executable: chmod +x update-zimaos.sh
# 3. Schedule it with cron (e.g., crontab -e) to run periodically.

# Navigate to the script's directory
cd "$(dirname "$0")"

# Check if we are inside a Git repository
if [ ! -d ".git" ]; then
    echo "Error: Not a git repository. Please configure a Git remote first."
    exit 1
fi

# Left behind while a pulled update is not running yet, so that the next run builds it
PENDING=".git/atreus-rebuild"

echo "Fetching remote updates..."
if ! git fetch origin main > /dev/null; then
    echo "Error: Could not fetch from the Git remote. Nothing was changed."
    exit 1
fi

# Get the current local and remote commit hashes
LOCAL=$(git rev-parse HEAD)
REMOTE=$(git rev-parse @{u} 2>/dev/null)

if [ -z "$REMOTE" ]; then
    echo "Error: Unable to fetch remote tracking branch. Ensure your local branch tracks a remote."
    exit 1
fi

if [ "$LOCAL" != "$REMOTE" ] || [ -e "$PENDING" ]; then
    echo "--------------------------------------------------------"
    echo "New updates found! Pulling latest changes..."
    echo "--------------------------------------------------------"
    if ! git pull origin main; then
        echo "Error: Could not pull the update, so nothing was rebuilt. See the message from git above."
        exit 1
    fi
    touch "$PENDING"
    
    echo "Rebuilding and restarting Docker containers..."
    if ! docker compose up -d --build; then
        echo "Error: The update was pulled but not rebuilt. The next run tries again."
        exit 1
    fi
    rm -f "$PENDING"
    
    echo "Cleaning up dangling images..."
    docker image prune -f
    
    echo "Update completed successfully!"
else
    echo "Already up-to-date."
fi
