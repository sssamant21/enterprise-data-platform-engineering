// Execute with mongosh on the isolated lab replica set, or Node for oracle tests.
function verify(rows) {
    if (rows.length !== 2) throw Error("unexpected order count");
    const byId = new Map(rows.map(row => [row._id, row]));
    for (const [id, tenant, state, revision] of [
        ["west-17", "west", "shipped", 2], ["east-17", "east", "open", 1]
    ]) {
        const row = byId.get(id);
        if (!row || row.tenant !== tenant || row.state !== state || row.rev !== revision)
            throw Error("unexpected order state: " + id);
    }
}

function runMongo(database) {
    const hello = database.adminCommand({hello: 1});
    if (hello.setName !== "booklab" || !hello.isWritablePrimary)
        throw Error("expected writable booklab replica set");
    const name = "book050_" + new ObjectId().toHexString();
    print("Lab database: " + name);
    const orders = database.getSiblingDB(name).orders;
    const wc = {w: "majority", wtimeout: 5000};
    orders.insertMany(["west","east"].map(tenant => ({
        _id: tenant + "-17", tenant, number: 17, state: "open", rev: 1
    })), {writeConcern: wc});
    orders.createIndex({tenant: 1, number: 1}, {unique: true});
    function claim() {
        return orders.updateOne({tenant: "west", number: 17, rev: 1, state: "open"},
            {$set: {state: "shipped"}, $inc: {rev: 1}}, {writeConcern: wc}).matchedCount;
    }
    if (claim() !== 1 || claim() !== 0) throw Error("conditional update failed");
    verify(orders.find({}).toArray());
    print("PASS: conditional update, stale retry and tenant reconciliation");
}

if (typeof db !== "undefined") {
    runMongo(db);
} else {
    const assert = require("node:assert/strict");
    const rows = [{_id:"west-17",tenant:"west",state:"shipped",rev:2},
                  {_id:"east-17",tenant:"east",state:"open",rev:1}];
    verify(rows);
    assert.throws(() => verify(rows.slice(1)));
    assert.throws(() => verify([rows[0], rows[0]]));
    assert.throws(() => verify([rows[0], {...rows[1], state:"shipped"}]));
    console.log("PASS: four offline reconciliation cases");
}
