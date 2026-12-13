FROM golang:1.27-bookworm

ARG SERVICE
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN go build -o /usr/local/bin/service ./cmd/${SERVICE}

EXPOSE 8000
CMD ["/usr/local/bin/service"]
