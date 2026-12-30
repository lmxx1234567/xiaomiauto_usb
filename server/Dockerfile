# syntax=docker/dockerfile:1
FROM debian:bookworm-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3 openssh-server util-linux \
    && rm -rf /var/lib/apt/lists/* /etc/ssh/ssh_host_* \
    && useradd --uid 10001 --create-home --shell /bin/sh xiaomiarchive \
    && passwd -d xiaomiarchive \
    && mkdir -p /data /hostkeys /keys /run/sshd /opt/xiaomiauto-usb/xiaomiauto_usb \
    && dpkg-query -W -f='${Package} ${Version}\n' > /opt/xiaomiauto-usb/packages.txt
COPY LICENSE /opt/xiaomiauto-usb/LICENSE
COPY xiaomiauto_usb/*.py /opt/xiaomiauto-usb/xiaomiauto_usb/
COPY server/sshd_config /etc/ssh/sshd_config
COPY --chmod=0755 server/entrypoint.sh server/receiver.sh /usr/local/bin/
EXPOSE 2222
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
