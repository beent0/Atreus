"""Makes the generated Android app dark around the page, whatever the phone is set to.

Capacitor's template follows the phone's light or dark mode, and its start screen is white. Atreus
has one dark theme, so on a light phone the start, the system bars, the message boxes and the date
picker were white. `capacitor.config.json` gives the web view itself the same night colour.
`npx cap add android` writes the project afresh, so this is run after it. Running twice changes
nothing.
"""
from pathlib import Path

STYLES = Path("android/app/src/main/res/values/styles.xml")
# --bg-app, --bg-card and --accent of frontend/styles.css
NIGHT, SURFACE, GOLD = "#0a1118", "#101c27", "#e8b44a"
# The names Capacitor's manifest and BridgeActivity use
NAMES = ("AppTheme", "AppTheme.NoActionBar", "AppTheme.NoActionBarLaunch")
THEME = f"""<?xml version="1.0" encoding="utf-8"?>
<resources>
    <style name="AppTheme" parent="Theme.AppCompat.NoActionBar">
        <item name="colorAccent">{GOLD}</item>
        <item name="android:colorBackground">{NIGHT}</item>
        <item name="android:windowBackground">{NIGHT}</item>
        <item name="android:alertDialogTheme">@style/AtreusDialog</item>
        <item name="android:datePickerDialogTheme">@style/AtreusDialog</item>
        <item name="android:timePickerDialogTheme">@style/AtreusDialog</item>
    </style>

    <style name="AppTheme.NoActionBar">
        <item name="windowActionBar">false</item>
        <item name="windowNoTitle">true</item>
        <item name="android:background">@null</item>
    </style>

    <style name="AppTheme.NoActionBarLaunch" parent="Theme.SplashScreen">
        <item name="windowSplashScreenBackground">{NIGHT}</item>
        <item name="android:windowBackground">{NIGHT}</item>
        <item name="android:windowLightStatusBar">false</item>
    </style>

    <style name="AtreusDialog" parent="android:Theme.Material.Dialog.Alert">
        <item name="android:colorAccent">{GOLD}</item>
        <item name="android:colorBackground">{SURFACE}</item>
        <item name="android:colorBackgroundFloating">{SURFACE}</item>
        <item name="android:datePickerStyle">@style/AtreusDatePicker</item>
    </style>

    <style name="AtreusDatePicker" parent="android:Widget.Material.DatePicker">
        <item name="android:headerBackground">{SURFACE}</item>
    </style>
</resources>
"""


def dark(styles: str) -> str:
    if any(f'<style name="{name}"' not in styles for name in NAMES):
        raise SystemExit(f"Expected the styles {', '.join(NAMES)}")
    return THEME


if __name__ == "__main__":
    STYLES.write_text(dark(STYLES.read_text()))
