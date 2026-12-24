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

# Check for Java
if ! command -v java &> /dev/null; then
    echo -e "${YELLOW}Warning: Java JDK was not detected in your PATH.${NC}"
    echo -e "You will need a JDK (e.g. OpenJDK 17 or higher) to build the APK."
    echo -e "Please install it via pacman:"
    echo -e "${YELLOW}👉 sudo pacman -S jdk-openjdk${NC}"
else
    echo -e "${GREEN}✔ Java JDK is installed (${C_JAVA:-$(java -version 2>&1 | head -n 1)})${NC}"
fi

# 2. Capacitor Initialisation
echo -e ""
echo -e "${BLUE}[2/4] Setting up Capacitor wrapper...${NC}"

# Create a package.json if not present
if [ ! -f "package.json" ]; then
    echo -e "${YELLOW}Initializing npm package...${NC}"
    npm init -y > /dev/null
fi

# Install capacitor dependencies
echo -e "${BLUE}Installing @capacitor/core and @capacitor/cli...${NC}"
npm install @capacitor/core @capacitor/cli --save-dev

# Initialize capacitor project if not initialized
if [ ! -f "capacitor.config.json" ] && [ ! -f "capacitor.config.ts" ]; then
    echo -e "${BLUE}Initializing Capacitor project configs...${NC}"
    npx cap init Atreus com.bento.atreus --web-dir=frontend
fi

# Install android platform wrapper
echo -e "${BLUE}Installing Capacitor Android platform...${NC}"
npm install @capacitor/android

# Android's Back button steps through the app's history instead of leaving it
npm install @capacitor/app

# Add android platform directory
if [ ! -d "android" ]; then
    echo -e "${BLUE}Adding Android project structure...${NC}"
    npx cap add android
fi

# The launcher icons come from assets/ (drawn by generate_icons.py)
npm install --save-dev @capacitor/assets
npx capacitor-assets generate --android

# 3. Synchronize Web Assets
echo -e ""
echo -e "${BLUE}[3/4] Syncing front-end assets and plugins to Android...${NC}"
npx cap sync
# atreus://signed-in brings Google sign-in back to the app
python3 scripts/android_deep_link.py
# The sign-in token stays on this phone
python3 scripts/android_no_backup.py

# 4. Compilation Instructions
echo -e ""
echo -e "${GREEN}✔ SUCCESS: Android project wrapper is fully configured!${NC}"
echo -e "--------------------------------------------------------"
echo -e "${YELLOW}HOW TO COMPILE YOUR APK:${NC}"
echo -e ""
echo -e "Option A: Build instantly using gradle (CLI):"
echo -e "👉 ${CYAN}cd android && ./gradlew assembleDebug${NC}"
echo -e "Your debug APK will be created at:"
echo -e "   ${CYAN}android/app/build/outputs/apk/debug/app-debug.apk${NC}"
echo ""
echo -e "Option B: Open the project in Android Studio (GUI):"
echo -e "👉 ${CYAN}npx cap open android${NC}"
echo -e "From there, go to Build > Build Bundle(s) / APK(s) > Build APK(s)"
echo -e "--------------------------------------------------------"
echo -e "${BLUE}Done! You can run this script again anytime to sync assets.${NC}"
