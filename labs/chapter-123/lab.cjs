// Synthetic, process-local Web Crypto exercise. No key or record is persisted.
const { webcrypto } = require('node:crypto');
const { subtle } = webcrypto;
const assert = require('node:assert/strict');
const { test } = require('node:test');

const encoder = new TextEncoder();
const dataAlgorithm = { name: 'AES-GCM', length: 256 };
const scope = { tenant: 'A', report: 'daily', release: 'r7' };
const message = 'synthetic aggregate: 42 parcels';

function params(context, iv) {
  const fields = [context.tenant, context.report, context.release];
  if (!fields.every(x => typeof x === 'string' && x.length > 0))
    throw new Error('missing context');
  return { name: 'AES-GCM', iv, tagLength: 128,
    additionalData: encoder.encode(JSON.stringify(['parcel-v1', ...fields])) };
}

class LocalRing {
  #keys = new Map();
  #active;

  async activate(id) {
    if (!id || this.#keys.has(id)) throw new Error('invalid key reference');
    const key = await subtle.generateKey({ name: 'AES-KW', length: 256 },
      false, ['wrapKey', 'unwrapKey']);
    this.#keys.set(id, key);
    this.#active = id;
  }

  async #wrap(key) {
    const id = this.#active;
    if (!id) throw new Error('no active key');
    const wrapped = await subtle.wrapKey('raw', key, this.#keys.get(id), 'AES-KW');
    return { id, wrapped };
  }

  async #unwrap(record, exportable) {
    const kek = this.#keys.get(record.id);
    if (!kek) throw new Error('unknown key reference');
    return subtle.unwrapKey('raw', record.wrapped, kek, 'AES-KW',
      dataAlgorithm, exportable, ['decrypt']);
  }

  async seal(text, expected) {
    const key = await subtle.generateKey(dataAlgorithm, true, ['encrypt']);
    const iv = webcrypto.getRandomValues(new Uint8Array(12));
    const body = await subtle.encrypt(params(expected, iv), key, encoder.encode(text));
    return { body, iv, ...await this.#wrap(key) };
  }

  async read(record, expected) {
    const key = await this.#unwrap(record, false);
    const plain = await subtle.decrypt(params(expected, record.iv), key, record.body);
    return new TextDecoder().decode(plain);
  }

  async rewrap(record) {
    const key = await this.#unwrap(record, true);
    return { ...record, ...await this.#wrap(key) };
  }
}

async function fixture() {
  const ring = new LocalRing();
  await ring.activate('k1');
  return { ring, record: await ring.seal(message, scope) };
}

test('authorized fixture round trip', async () => {
  const { ring, record } = await fixture();
  assert.equal(await ring.read(record, scope), message);
});

test('expected context must match', async () => {
  const { ring, record } = await fixture();
  for (const field of ['tenant', 'report', 'release']) {
    await assert.rejects(ring.read(record, { ...scope, [field]: 'other' }),
      { name: 'OperationError' });
  }
});

test('required context', async () => {
  const { ring, record } = await fixture();
  await assert.rejects(ring.read(record, {}), /missing context/);
});

test('new writes use the new key and old records remain readable', async () => {
  const { ring, record } = await fixture();
  await ring.activate('k2');
  const next = await ring.seal(message, scope);
  assert.equal(record.id, 'k1');
  assert.equal(next.id, 'k2');
  for (const item of [record, next]) assert.equal(await ring.read(item, scope), message);
});

test('rewrap preserves payload and leaves original intact', async () => {
  const { ring, record } = await fixture();
  await ring.activate('k2');
  const next = await ring.rewrap(record);
  assert.equal(next.id, 'k2');
  assert.equal(record.id, 'k1');
  assert.deepEqual(next.body, record.body);
  assert.deepEqual(next.iv, record.iv);
  assert.equal(await ring.read(next, scope), message);
  assert.equal(await ring.read(record, scope), message);
});

test('missing key is a hard failure, original ring still works', async () => {
  const { ring, record } = await fixture();
  await assert.rejects(new LocalRing().read(record, scope), /unknown key reference/);
  assert.equal(await ring.read(record, scope), message);
});

test('duplicate reference rejected', async () => {
  const { ring } = await fixture();
  await assert.rejects(ring.activate('k1'), /invalid key reference/);
});

test('no write without active key', async () => {
  await assert.rejects(new LocalRing().seal(message, scope), /no active key/);
});
