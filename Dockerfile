FROM node:22-alpine
WORKDIR /app
COPY r16b5-server.zip /tmp/r16b5-server.zip
RUN apk add --no-cache unzip \
    && echo "0087600df20472980a95911a816903c4fcf8c199b1b3170bf15d835b0631e325  /tmp/r16b5-server.zip" | sha256sum -c - \
    && unzip -tq /tmp/r16b5-server.zip \
    && unzip -q /tmp/r16b5-server.zip -d /app \
    && rm /tmp/r16b5-server.zip \
    && npm test
ENV NODE_ENV=production PORT=10000
EXPOSE 10000
USER node
CMD ["node", "server.js"]
