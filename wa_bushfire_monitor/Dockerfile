FROM python:3.14.6-alpine3.24@sha256:26730869004e2b9c4b9ad09cab8625e81d256d1ce97e72df5520e806b1709f92

ARG BUILD_ARCH
ARG BUILD_VERSION=0.5.0
LABEL io.hass.name="Western Australia Bushfire Monitor" \
      io.hass.description="Supplementary Emergency WA feed monitoring" \
      io.hass.type="app" \
      io.hass.version="${BUILD_VERSION}" \
      io.hass.arch="${BUILD_ARCH}" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY wa_bushfire_monitor ./wa_bushfire_monitor
CMD ["python", "-m", "wa_bushfire_monitor", "run"]
