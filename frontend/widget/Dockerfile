FROM nginx:1.27-alpine

COPY frontend/widget/public /usr/share/nginx/html
EXPOSE 8080
CMD ["nginx", "-g", "daemon off;"]
