FROM maven:3.9-eclipse-temurin-25 AS build

WORKDIR /src
COPY pom.xml .
RUN mvn -B -q dependency:go-offline
COPY src ./src
RUN mvn -B -q package

FROM eclipse-temurin:25-jre

RUN useradd --system --uid 10001 --create-home cardswitch
WORKDIR /opt/cardswitch
COPY --from=build /src/target/lib ./lib
COPY --from=build /src/target/cardswitch.jar .
COPY deploy ./deploy
RUN mkdir log && chown 10001:10001 log
USER 10001
EXPOSE 8000
CMD ["java", "-XX:MaxRAMPercentage=75", "-jar", "cardswitch.jar"]
