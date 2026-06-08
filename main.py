import os
import re
import time
import logging
from datetime import datetime

import requests

from dotenv import load_dotenv

from appium import webdriver
from appium.options.android import UiAutomator2Options
from appium.webdriver.common.appiumby import AppiumBy

from selenium.common.exceptions import (
    InvalidSessionIdException,
    WebDriverException,
)

# =====================================================
# CONFIG
# =====================================================

load_dotenv()

APPIUM_URL = os.getenv("APPIUM_URL")
DEVICE_UDID = os.getenv("DEVICE_UDID")

TELEGRAM_BOT_TOKEN = os.getenv(
    "TELEGRAM_BOT_TOKEN"
)

TELEGRAM_CHAT_ID = os.getenv(
    "TELEGRAM_CHAT_ID"
)

TELEGRAM_TOPIC_ID = int(
    os.getenv("TELEGRAM_TOPIC_ID", "0")
)

CHECK_INTERVAL = int(
    os.getenv("CHECK_INTERVAL", "60")
)

SCREENSHOTS_ENABLED = (
    os.getenv(
        "SCREENSHOTS_ENABLED",
        "true"
    ).lower() == "true"
)

DELETE_SCREENSHOTS_AFTER_SEND = (
    os.getenv(
        "DELETE_SCREENSHOTS_AFTER_SEND",
        "true"
    ).lower() == "true"
)

GOOGLE_PHOTOS_PACKAGE = (
    "com.google.android.apps.photos"
)

SCREENSHOT_DIR = "screenshots"

os.makedirs(
    SCREENSHOT_DIR,
    exist_ok=True
)

# =====================================================
# LOGGING
# =====================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

# =====================================================
# TELEGRAM
# =====================================================

def send_message(text):

    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
    }

    if TELEGRAM_TOPIC_ID:
        payload[
            "message_thread_id"
        ] = TELEGRAM_TOPIC_ID

    r = requests.post(
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
        json=payload,
        timeout=30,
    )

    r.raise_for_status()


def send_photo(path, caption):

    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "caption": caption,
    }

    if TELEGRAM_TOPIC_ID:
        payload[
            "message_thread_id"
        ] = TELEGRAM_TOPIC_ID

    with open(path, "rb") as photo:

        r = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto",
            data=payload,
            files={
                "photo": photo
            },
            timeout=60,
        )

        r.raise_for_status()

# =====================================================
# SCREENSHOT
# =====================================================

def take_screenshot(driver):

    filename = (
        datetime.now().strftime(
            "%Y%m%d-%H%M%S.png"
        )
    )

    path = os.path.join(
        SCREENSHOT_DIR,
        filename
    )

    driver.save_screenshot(path)

    return path


def send_update(driver, text):

    if SCREENSHOTS_ENABLED:

        screenshot = take_screenshot(
            driver
        )

        send_photo(
            screenshot,
            text
        )

        if (
            DELETE_SCREENSHOTS_AFTER_SEND
            and os.path.exists(
                screenshot
            )
        ):
            os.remove(
                screenshot
            )

    else:

        send_message(text)

# =====================================================
# APPIUM
# =====================================================

def create_driver():

    options = UiAutomator2Options()

    options.platform_name = "Android"
    options.device_name = "Android"
    options.automation_name = (
        "UiAutomator2"
    )

    options.udid = DEVICE_UDID

    options.new_command_timeout = (
        86400
    )

    options.set_capability(
        "uiautomator2ServerLaunchTimeout",
        120000,
    )

    logging.info(
        "Connecting to Appium..."
    )

    driver = webdriver.Remote(
        APPIUM_URL,
        options=options,
    )

    driver.activate_app(
        GOOGLE_PHOTOS_PACKAGE
    )

    logging.info(
        "Google Photos opened"
    )

    return driver


def reconnect_driver(driver=None):

    try:
        if driver:
            driver.quit()
    except:
        pass

    while True:

        try:

            return create_driver()

        except Exception as e:

            logging.error(
                f"Reconnect failed: {e}"
            )

            time.sleep(15)

# =====================================================
# STATUS
# =====================================================

def get_backup_status(driver):

    elements = driver.find_elements(
        AppiumBy.XPATH,
        "//*[@text]"
    )

    texts = []

    for element in elements:

        try:

            text = (
                element.text.strip()
            )

            if text:
                texts.append(text)

        except:
            pass

    completed = False
    backup_text = None
    eta_text = None
    photos_remaining = None

    for text in texts:

        lower = text.lower()

        if (
            "backup complete"
            in lower
        ):
            completed = True
            backup_text = text

        elif (
            "backing up"
            in lower
        ):

            backup_text = text

            match = re.search(
                r"backing up\s+([\d,]+)\s+photos?",
                text,
                re.IGNORECASE,
            )

            if match:

                photos_remaining = int(
                    match.group(1)
                    .replace(",", "")
                )

        elif "remaining" in lower:

            eta_text = text

    return {
        "completed": completed,
        "backup_text": backup_text,
        "eta_text": eta_text,
        "photos_remaining":
            photos_remaining,
    }

# =====================================================
# MAIN
# =====================================================

def main():

    driver = reconnect_driver()

    last_status = None

    while True:

        try:

            logging.info(
                "Checking backup status..."
            )

            status = (
                get_backup_status(
                    driver
                )
            )

            backup_text = (
                status["backup_text"]
                or "Unknown"
            )

            eta_text = (
                status["eta_text"]
                or "Unknown"
            )

            photos = (
                status[
                    "photos_remaining"
                ]
            )

            logging.info(
                f"Status: {backup_text}"
            )

            logging.info(
                f"ETA: {eta_text}"
            )

            if photos is not None:

                logging.info(
                    f"Photos remaining: "
                    f"{photos}"
                )

            current_status = (
                f"{backup_text}|"
                f"{eta_text}"
            )

            if (
                current_status
                != last_status
            ):

                caption = (
                    "📸 Google Photos Backup\n\n"
                    f"Status: "
                    f"{backup_text}\n"
                    f"Remaining: "
                    f"{photos if photos is not None else 'Unknown'}\n"
                    f"ETA: "
                    f"{eta_text}\n\n"
                    f"Updated: "
                    f"{datetime.now():%Y-%m-%d %H:%M:%S}"
                )

                send_update(
                    driver,
                    caption
                )

                last_status = (
                    current_status
                )

            if status["completed"]:

                send_update(
                    driver,
                    "✅ Backup Complete\n\n"
                    "All photos uploaded."
                )

                logging.info(
                    "Backup complete"
                )

                break

            time.sleep(
                CHECK_INTERVAL
            )

        except (
            InvalidSessionIdException,
            WebDriverException,
        ):

            logging.warning(
                "Session lost. Reconnecting..."
            )

            driver = (
                reconnect_driver(
                    driver
                )
            )

        except Exception as e:

            logging.exception(
                f"Unexpected error: {e}"
            )

            time.sleep(30)

    try:
        driver.quit()
    except:
        pass


if __name__ == "__main__":
    main()
