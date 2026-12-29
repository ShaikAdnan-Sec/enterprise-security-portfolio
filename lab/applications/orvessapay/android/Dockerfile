FROM eclipse-temurin:25-jdk-noble
ARG TOOLS=commandlinetools-linux-9862592_latest.zip
ENV ANDROID_HOME=/opt/android GRADLE_USER_HOME=/home/builder/.gradle
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl python3 python3-pytest unzip && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 10001 --create-home builder \
 && mkdir -p $ANDROID_HOME && chown builder $ANDROID_HOME
USER builder
RUN cd /tmp && curl -fsSLo tools.zip https://dl.google.com/android/repository/$TOOLS \
 && unzip -q tools.zip -d $ANDROID_HOME/bootstrap && rm tools.zip \
 && yes | $ANDROID_HOME/bootstrap/cmdline-tools/bin/sdkmanager --sdk_root=$ANDROID_HOME --licenses >/dev/null \
 && $ANDROID_HOME/bootstrap/cmdline-tools/bin/sdkmanager --sdk_root=$ANDROID_HOME "cmdline-tools;24.0" "platforms;android-37.2" "build-tools;37.0.0" "platform-tools" >/dev/null \
 && rm -rf $ANDROID_HOME/bootstrap \
 && mkdir -p /home/builder/.gradle
ENV PATH=$ANDROID_HOME/cmdline-tools/24.0/bin:$ANDROID_HOME/build-tools/37.0.0:$PATH
WORKDIR /src
