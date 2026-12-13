# Chapter 050 lab — MongoDB dispatch integration

From the repository root enter `labs/chapter-050`. The offline check uses Node 24.24.0:

```sh
node --check integration.js
node integration.js
```

Expect four passing reconciliation cases. For the integration branch, use a disposable Docker engine and an unused container name. The commands target the MongoDB 8.0 image series. Record the image ID and exact server and shell builds for a repeatable deployment trial.

```sh
docker run -d --name book050-lab --network none mongo:8.0 --replSet booklab --bind_ip 127.0.0.1
docker exec book050-lab mongosh --quiet --eval 'db.version()'
docker exec book050-lab mongosh --version
docker inspect --format '{{.Image}}' book050-lab
docker exec book050-lab mongosh --quiet --eval 'rs.initiate({_id:"booklab",members:[{_id:0,host:"localhost:27017"}]})'
docker exec book050-lab mongosh --quiet --eval 'db.hello().isWritablePrimary'
```

Wait for the server to accept connections before initiating. Repeat the hello check until true. Copy the fixture and run against the local primary:

```sh
docker cp integration.js book050-lab:/tmp/book050-integration.js
docker exec book050-lab mongosh --quiet --file /tmp/book050-integration.js
```

Expect a generated database name and PASS for conditional update, stale retry and tenant reconciliation. Preserve output before cleanup. Stop and remove only the disposable container created for this exercise, including its anonymous lab volumes:

```sh
docker stop book050-lab
docker rm -v book050-lab
```

[Chapter](../../chapters/050-mongodb-production-integration-lab.md) · [Evidence](VALIDATION.txt)
