#!/usr/bin/env python3

import argparse
import os
import sys
import traceback
import boto3
import kizano
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError, Dialog

log = kizano.getLogger('reboot-iot-router')
SNS_TARGET = 'arn:aws:sns:us-east-1:488822841584:Error'

def send_sns_notification(subject: str, message: str) -> None:
    """Send an SNS notification."""
    try:
        sns = boto3.client("sns")
        message = sns.publish(
            TopicArn=SNS_TARGET,
            Subject=subject,
            Message=message
        )
        log.info(f"Error notification sent to SNS target: {message}")
    except Exception as e:
        log.error(f"Failed to send SNS notification: {e}")


def main() -> None:
    log.info('Running the IOT Rebooter.')
    # 1. Parse command line arguments
    parser = argparse.ArgumentParser(description="Automate TP-Link Wi-Fi Router Reboot")
    parser.add_argument(
        "--headless",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Run browser in headless mode (default: True)"
    )
    parser.add_argument(
        "--router",
        default="https://iot.asthralios.net",
        help="Location of target router (default: https://iot.asthralios.net)"
    )
    args = parser.parse_args()

    # 2. Parse environment variables
    admin_password = os.getenv("ADMIN_PASSWORD", "")

    if not admin_password:
        error_msg = "ADMIN_PASSWORD environment variable is not set."
        log.error(f"{error_msg}")
        send_sns_notification("TP Wi-Fi Router Restart", error_msg)
        sys.exit(1)

    with sync_playwright() as p:
        browser = None
        try:
            # Launch Chromium browser
            browser = p.chromium.launch(headless=args.headless)
            page = browser.new_page()

            # Set up dialog handler to automatically accept dialogs/alerts
            def handle_dialog(dialog: Dialog):
                log.info(f"Dialog detected: '{dialog.message}'. Accepting...")
                dialog.accept()

            page.on("dialog", handle_dialog)

            # Navigate to router URL
            log.info(f"Navigating to {args.router}...")
            page.goto(args.router, wait_until="networkidle")

            # Search for password input and fill it
            log.info("Filling password field...")
            password_input = page.locator("#pcPassword")
            password_input.wait_for(state="visible", timeout=10000)
            password_input.fill(admin_password)
            password_input.press("Enter")

            # Wait for main page and frames to load
            page.wait_for_load_state("networkidle")

            # Find frame1 and click menu_tools
            log.info("Locating 'frame1' and clicking 'System Tools' menu...")
            frame1 = page.frame_locator("#frame1")
            menu_tools = frame1.locator("#menu_tools")
            menu_tools.wait_for(state="visible", timeout=10000)
            menu_tools.click()

            # Click menu_restart in frame1
            log.info("Clicking 'Reboot' menu option in 'frame1'...")
            menu_restart = frame1.locator("#menu_restart")
            menu_restart.wait_for(state="visible", timeout=10000)
            menu_restart.click()

            # Find frame2 and click button_reboot
            log.info("Locating 'frame2' and clicking 'Reboot' button...")
            frame2 = page.frame_locator("#frame2")
            button_reboot = frame2.locator("#button_reboot")
            button_reboot.wait_for(state="visible", timeout=10000)

            # Click the reboot button; the registered dialog handler will auto-accept the confirm popup
            button_reboot.click()

            # Brief pause to ensure the request is dispatched before closing
            page.wait_for_timeout(8000)

            # Log success
            log.info("[SUCCESS] Completion of the reboot of the wi-fi router.")

        except (PlaywrightTimeoutError, Exception) as err:
            err_details = traceback.format_exc()
            error_message = f"An error occurred during router reboot:\n\n{err_details}"
            log.error(f"{error_message}")

            # Send AWS SNS notification on error
            send_sns_notification(
                subject="TP Wi-Fi Router Restart",
                message=error_message
            )
            sys.exit(1)

        finally:
            if browser:
                browser.close()

    sys.exit(0)


if __name__ == "__main__":
    main()
