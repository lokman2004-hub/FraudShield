set -euC
umask 077
sed "s/PASSWORD_HEX/$(openssl rand -hex 20)/g;s/SECRET_HEX/$(openssl rand -hex 32)/g" .env.example > .env
