FROM mcr.microsoft.com/dotnet/sdk:10.0.405-noble AS build
WORKDIR /src
COPY global.json Directory.Build.props Directory.Packages.props ./
COPY src/Orvessa.Settlement.Domain/Orvessa.Settlement.Domain.csproj src/Orvessa.Settlement.Domain/
COPY src/Orvessa.Settlement.Data/Orvessa.Settlement.Data.csproj src/Orvessa.Settlement.Data/
COPY src/Orvessa.Settlement.Web/Orvessa.Settlement.Web.csproj src/Orvessa.Settlement.Web/
COPY src/Orvessa.Settlement.Ops/Orvessa.Settlement.Ops.csproj src/Orvessa.Settlement.Ops/
RUN dotnet restore src/Orvessa.Settlement.Web/Orvessa.Settlement.Web.csproj && dotnet restore src/Orvessa.Settlement.Ops/Orvessa.Settlement.Ops.csproj
COPY src/ src/
RUN dotnet publish src/Orvessa.Settlement.Web/Orvessa.Settlement.Web.csproj -c Release -o /web --no-restore \
    && dotnet publish src/Orvessa.Settlement.Ops/Orvessa.Settlement.Ops.csproj -c Release -o /ops --no-restore

FROM mcr.microsoft.com/dotnet/aspnet:10.0.16-noble-chiseled-extra AS ops
WORKDIR /app
COPY --from=build /ops .
ENV ASPNETCORE_HTTP_PORTS=8080 DOTNET_gcServer=0
USER 1654
EXPOSE 8080
ENTRYPOINT ["dotnet", "Orvessa.Settlement.Ops.dll"]
CMD ["bank"]

FROM mcr.microsoft.com/dotnet/aspnet:10.0.16-noble-chiseled-extra AS web
WORKDIR /app
COPY --from=build /web .
ENV ASPNETCORE_HTTP_PORTS=8080 DOTNET_gcServer=0
USER 1654
EXPOSE 8080
ENTRYPOINT ["dotnet", "Orvessa.Settlement.Web.dll"]
