# --- build stage ---
FROM maven:3.10.2-eclipse-temurin-27 AS build
WORKDIR /app
COPY pom.xml .
RUN mvn -q -B dependency:go-offline
COPY src ./src
# Dropbox conflict copies are extra .java files with the same class name.
# .dockerignore skips them; this also drops any copy that still entered the context.
RUN find src \( -name '*Конфликтующая копия*' -o -name '*conflicted copy*' \) -delete
RUN mvn -q -B -DskipTests package

# --- run stage ---
FROM eclipse-temurin:21-jre
WORKDIR /app
COPY --from=build /app/target/planirovanie-api-1.0.0.jar app.jar
EXPOSE 8080
ENTRYPOINT ["java", "-jar", "app.jar"]
