import os
import sys
import logging
from keep_alive import start_24_7

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

def main():
    logger.info("Bot o'chirib tashlandi yoki to'xtatildi.")
    sys.exit(0)

if __name__ == '__main__':
    start_24_7()
    main()
