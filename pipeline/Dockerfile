# Geology OBF builder for OsmAnd: every tool the pipeline needs, in one image.
#   docker build -t geology-obf .
#   docker run --rm -v "$PWD/geology-data:/data" geology-obf colorado
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive PIP_BREAK_SYSTEM_PACKAGES=1
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-pip python3-gdal python3-shapely python3-requests python3-lxml \
      python3-protobuf python3-packaging gdal-bin libsqlite3-mod-spatialite openjdk-17-jre-headless \
      curl unzip ca-certificates \
 && pip install --no-cache-dir --no-deps ogr2osm==1.2.1 \
 && pip install --no-cache-dir mapbox-vector-tile==2.2.0 \
 && rm -rf /var/lib/apt/lists/*
# OsmAndMapCreator (OsmAnd's own OBF builder). The nightly is the only build
# OsmAnd publishes; pass --build-arg MC_URL=... to pin another copy.
ARG MC_URL=https://download.osmand.net/latest-night-build/OsmAndMapCreator-main.zip
RUN curl -fsSL "$MC_URL" -o /tmp/mc.zip && mkdir -p /opt/mc && unzip -q /tmp/mc.zip -d /opt/mc \
 && rm /tmp/mc.zip && chmod +x /opt/mc/*.sh
COPY . /opt/geology
RUN chmod +x /opt/geology/scripts/*.sh /opt/geology/scripts/*.py /opt/geology/build.py
ENV MC_DIR=/opt/mc JAVA_OPTS=-Xmx4g
WORKDIR /data
VOLUME /data
ENTRYPOINT ["python3", "/opt/geology/build.py"]
CMD ["--help"]
