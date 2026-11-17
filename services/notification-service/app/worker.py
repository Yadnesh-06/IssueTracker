import logging
import os
import signal
import time

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(message)s",
)

running = True


def stop_worker(*_args):
    global running
    running = False


signal.signal(signal.SIGTERM, stop_worker)
signal.signal(signal.SIGINT, stop_worker)

logging.getLogger(__name__).info("%s worker placeholder started", os.getenv("SERVICE_NAME", "unknown"))

while running:
    time.sleep(5)

logging.getLogger(__name__).info("Worker stopped")
