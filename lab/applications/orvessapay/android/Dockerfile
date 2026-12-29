FROM eclipse-temurin:25-jdk-noble@sha256:4b8048a40721206a8880e8cd3a6a699fb3d94be4afb5c8ff587bbd8b303149a1
ARG TOOLS=commandlinetools-linux-17093898_latest.zip
ARG TOOLS_SHA256=c71a5ad028f8cd0ed744b0876beb0007f93d082a7ba3e215685bb2b6420da9d3
ENV ANDROID_HOME=/opt/android GRADLE_USER_HOME=/home/builder/.gradle
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl python3 python3-venv unzip && rm -rf /var/lib/apt/lists/* \
 && python3 -m venv /opt/python && /opt/python/bin/pip install --no-cache-dir pytest==9.2.0 \
 && useradd --uid 10001 --create-home builder \
 && mkdir -p $ANDROID_HOME && chown builder $ANDROID_HOME
USER builder
RUN cd /tmp && curl -fsSLo tools.zip https://dl.google.com/android/repository/$TOOLS \
 && echo "$TOOLS_SHA256  tools.zip" | sha256sum -c - \
 && mkdir -p $ANDROID_HOME/cmdline-tools && unzip -q tools.zip -d $ANDROID_HOME/cmdline-tools \
 && mv $ANDROID_HOME/cmdline-tools/cmdline-tools $ANDROID_HOME/cmdline-tools/24.0 && rm tools.zip \
 && yes | $ANDROID_HOME/cmdline-tools/24.0/bin/sdkmanager --licenses >/dev/null \
 && $ANDROID_HOME/cmdline-tools/24.0/bin/sdkmanager "platforms;android-37.2" "build-tools;37.0.0" "platform-tools" >/dev/null \
 && chmod -R a+rX $ANDROID_HOME \
 && mkdir -p /home/builder/.gradle
ENV PATH=/opt/python/bin:$ANDROID_HOME/cmdline-tools/24.0/bin:$ANDROID_HOME/build-tools/37.0.0:$PATH
WORKDIR /src
