FROM mcr.microsoft.com/dotnet/sdk:10.0.405-noble AS build
WORKDIR /src
COPY global.json Directory.Build.props Directory.Packages.props Sendera.Lms.slnx ./
COPY src/Sendera.Lms.Domain/Sendera.Lms.Domain.csproj src/Sendera.Lms.Domain/
COPY src/Sendera.Lms.Web/Sendera.Lms.Web.csproj src/Sendera.Lms.Web/
RUN dotnet restore src/Sendera.Lms.Web/Sendera.Lms.Web.csproj
COPY src/ src/
RUN dotnet publish src/Sendera.Lms.Web/Sendera.Lms.Web.csproj -c Release -o /app --no-restore \
    && mkdir -p /state/keys

FROM mcr.microsoft.com/dotnet/aspnet:10.0.16-noble-chiseled-extra
WORKDIR /app
COPY --from=build /app .
COPY --from=build --chown=1654:1654 /state/keys /var/lib/lms/keys
ENV ASPNETCORE_HTTP_PORTS=8080 \
    TZ=Asia/Kuching \
    DOTNET_gcServer=0
USER 1654
EXPOSE 8080
ENTRYPOINT ["dotnet", "Sendera.Lms.Web.dll"]
