// Runs ONE small structuring pattern for real on Solana devnet:
//   source -> 12 temporary mule wallets -> 1 collector
// Saves devnet_tx.csv (Ringer format) so `python ringer.py --devnet devnet_tx.csv` can score it.
// Safety: refuses mainnet; mule/collector keys live in memory only; test SOL only.
import {
  Keypair, Connection, clusterApiUrl, LAMPORTS_PER_SOL,
  SystemProgram, Transaction, sendAndConfirmTransaction,
} from '@solana/web3.js';
import fs from 'node:fs';

const MAINNET_GENESIS = '5eykt4UsFv8P8NJdTREpY1vzqKqZKvdpKuc147dw2N9d';
const RPC = clusterApiUrl('devnet');
const conn = new Connection(RPC, 'confirmed');

const genesis = await conn.getGenesisHash();
if (genesis === MAINNET_GENESIS || !RPC.includes('devnet')) {
  console.error('Refusing to run: this tool only runs on devnet/localnet.');
  process.exit(1);
}

const w = JSON.parse(fs.readFileSync('wallets.json', 'utf8'));
const source = Keypair.fromSecretKey(Uint8Array.from(w.business));
const N = 12;
const mules = Array.from({ length: N }, () => Keypair.generate());
const collector = Keypair.generate();
const EACH = 0.002 * LAMPORTS_PER_SOL;
const rows = [];
const link = (s) => `https://explorer.solana.com/tx/${s}?cluster=devnet`;

console.log(`Source ${source.publicKey.toBase58()}`);
const bal = await conn.getBalance(source.publicKey);
if (bal < 0.05 * LAMPORTS_PER_SOL) {
  console.error('Source needs at least 0.05 devnet SOL. Run node setup.mjs or use faucet.solana.com.');
  process.exit(1);
}

// Step 1: fan-out (one transaction, 12 transfers)
const fanOut = new Transaction();
for (const m of mules)
  fanOut.add(SystemProgram.transfer({ fromPubkey: source.publicKey, toPubkey: m.publicKey, lamports: EACH }));
const sig1 = await sendAndConfirmTransaction(conn, fanOut, [source]);
const t1 = Math.floor(Date.now() / 1000);
for (const m of mules) rows.push([t1, source.publicKey.toBase58(), m.publicKey.toBase58(), EACH / LAMPORTS_PER_SOL, sig1]);
console.log(`Fan-out  ${link(sig1)}`);

await new Promise((r) => setTimeout(r, 25_000)); // mules hold funds briefly, like real layering

// Step 2: fan-in (mules forward everything to the collector; source pays the fee).
// Every mule must sign, and 13 signatures exceed Solana's 1232-byte tx limit,
// so the fan-in is sent in batches of 4 mules per transaction.
const BATCH = 4;
for (let i = 0; i < mules.length; i += BATCH) {
  const group = mules.slice(i, i + BATCH);
  const fanIn = new Transaction();
  for (const m of group)
    fanIn.add(SystemProgram.transfer({ fromPubkey: m.publicKey, toPubkey: collector.publicKey, lamports: EACH }));
  fanIn.feePayer = source.publicKey;
  const sig2 = await sendAndConfirmTransaction(conn, fanIn, [source, ...group]);
  const t2 = Math.floor(Date.now() / 1000);
  for (const m of group) rows.push([t2, m.publicKey.toBase58(), collector.publicKey.toBase58(), EACH / LAMPORTS_PER_SOL, sig2]);
  console.log(`Fan-in   ${link(sig2)}`);
}

const csv = ['timestamp,from_wallet,to_wallet,amount,tx_id', ...rows.map((r) => r.join(','))].join('\n');
fs.writeFileSync('devnet_tx.csv', csv);
console.log(`\nSaved devnet_tx.csv (${rows.length} transfers). Collector: ${collector.publicKey.toBase58()}`);
console.log('Now run:  python ringer.py --devnet devnet_tx.csv');
