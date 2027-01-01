#!/bin/bash
# Stop at the first step that fails, and work here wherever it is started from
set -e
cd "$(dirname "$0")"

# Color configuration
RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0;37m' # No Color

clear || true
echo -e "${CYAN}========================================================${NC}"
echo -e "${CYAN}             ATREUS ANDROID APK BUILDER                ${NC}"
echo -e "${CYAN}========================================================${NC}"
echo ""

# 1. Dependency Checks
echo -e "${BLUE}[1/4] Checking environment dependencies...${NC}"

# Check for Node/NPM
if ! command -v node &> /dev/null || ! command -v npm &> /dev/null; then
    echo -e "${RED}Error: Node.js and NPM are required to bundle the Android application.${NC}"
    echo -e "Please install them via pacman:"
    echo -e "${YELLOW}👉 sudo pacman -S nodejs npm${NC}"
    exit 1
else
    echo -e "${GREEN}✔ Node.js and NPM are installed (${C_NODE:-$(node -v)})${NC}"
fi

# Check for Java: Capacitor needs 21, and Gradle cannot run on the newest ones.
# Gradle takes JAVA_HOME first, then the PATH.
JAVA="${JAVA_HOME:+$JAVA_HOME/bin/}java"
JAVA_MAJOR=$("$JAVA" -version 2>&1 | sed -n 's/.* version "\([0-9]*\).*/\1/p' || true)
# A JDK has javac beside its java; a runtime alone cannot build.
if [ "$JAVA_MAJOR" != "21" ] || ! command -v "${JAVA}c" > /dev/null; then
    echo -e "${RED}Error: JDK 21 is required to build the APK.${NC}"
    echo -e "Looked at: $JAVA (version: ${JAVA_MAJOR:-none}), and for ${JAVA}c beside it."
    echo -e "Install it via pacman, then run this script again with it:"
    echo -e "${YELLOW}👉 sudo pacman -S jdk21-openjdk${NC}"
    echo -e "${YELLOW}👉 export JAVA_HOME=/usr/lib/jvm/java-21-openjdk${NC}"
    exit 1
fi
echo -e "${GREEN}✔ JDK 21 is installed${NC}"

# The server's code goes into the app with Python 3.13, and one package of it is compiled here.
for TOOL in rustup python3.13; do
    if ! command -v "$TOOL" > /dev/null; then
        echo -e "${RED}Error: $TOOL is required to put the server's code in the app.${NC}"
        exit 1
    fi
done

# 2. Capacitor Initialisation
echo -e ""
echo -e "${BLUE}[2/4] Setting up Capacitor wrapper...${NC}"

# The versions in package-lock.json, as the release is built with
echo -e "${BLUE}Installing the locked npm packages...${NC}"
npm ci

# Initialize capacitor project if not initialized
if [ ! -f "capacitor.config.json" ] && [ ! -f "capacitor.config.ts" ]; then
    echo -e "${BLUE}Initializing Capacitor project configs...${NC}"
    npx cap init Atreus com.bento.atreus --web-dir=frontend
fi

# Add android platform directory
if [ ! -d "android" ]; then
    echo -e "${BLUE}Adding Android project structure...${NC}"
    npx cap add android
fi

# The launcher icons come from assets/ (drawn by generate_icons.py)
npx capacitor-assets generate --android

# 3. Synchronize Web Assets
echo -e ""
echo -e "${BLUE}[3/4] Syncing front-end assets and plugins to Android...${NC}"
npx cap sync
# atreus://signed-in brings Google sign-in back to the app
python3 scripts/android_deep_link.py
# Links and text shared from other apps open the add form
python3 scripts/android_share.py
# The sign-in token stays on this phone
python3 scripts/android_no_backup.py
# Reminders come on time, with their own status bar icon
python3 scripts/android_reminders.py
# Dark at the start and in message boxes too, on a phone in light mode
python3 scripts/android_theme.py
# The server's code goes in too, for tasks kept on the phone. Its one compiled package is built
# here the first time, with Rust and the Android NDK.
python3 scripts/android_wheels.py
python3 scripts/android_on_device.py

# 4. Compilation Instructions
echo -e ""
echo -e "${GREEN}✔ SUCCESS: Android project wrapper is fully configured!${NC}"
echo -e "--------------------------------------------------------"
echo -e "${YELLOW}HOW TO COMPILE YOUR APK:${NC}"
echo -e ""
echo -e "Option A: Build instantly using gradle (CLI):"
echo -e "This needs the Android SDK, with ANDROID_HOME set to its folder."
echo -e "👉 ${CYAN}cd android && ./gradlew assembleDebug${NC}"
echo -e "Your debug APK will be created at:"
echo -e "   ${CYAN}android/app/build/outputs/apk/debug/app-debug.apk${NC}"
echo ""
echo -e "Option B: Open the project in Android Studio (GUI):"
echo -e "👉 ${CYAN}npx cap open android${NC}"
echo -e "From there, go to Build > Build Bundle(s) / APK(s) > Build APK(s)"
echo -e "--------------------------------------------------------"
echo -e "${BLUE}Done! You can run this script again anytime to sync assets.${NC}"
