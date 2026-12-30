#!/bin/sh
set -eu
umask 077
export PYTHONPATH=/opt/xiaomiauto-usb
case "$(cat /run/sshd/receiver-mode)" in
    0) exec /usr/bin/python3 -P -m xiaomiauto_usb serve /data ;;
    1) exec /usr/bin/python3 -P -m xiaomiauto_usb serve /data --large-chunks ;;
    *) exit 1 ;;
esac
