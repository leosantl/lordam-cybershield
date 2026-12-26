Gerar certificado self-signed de desenvolvimento:
openssl req -x509 -newkey rsa:4096 -keyout dev.key -out dev.crt -days 365 -nodes -subj "/CN=localhost"
