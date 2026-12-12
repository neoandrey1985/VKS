FROM nginx:1.29-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY index.html /usr/share/nginx/html/index.html
COPY favicon.svg /usr/share/nginx/html/favicon.svg
COPY vendor /usr/share/nginx/html/vendor
COPY docs /usr/share/nginx/html/docs
EXPOSE 80
