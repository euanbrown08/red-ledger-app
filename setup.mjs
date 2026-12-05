// Creates 3 devnet test wallets (business, supplier, scammer) and saves them in wallets.json.
// Devnet only: play money. Never commit wallets.json.
import { Keypair, Connection, clusterApiUrl, LAMPORTS_PER_SOL } from '@solana/web3.js';
import fs from 'node:fs';

const FILE = 'wallets.json';
const conn = new Connection(clusterApiUrl('devnet'), 'confirmed');

let wallets;
if (fs.existsSync(FILE)) {
  wallets = JSON.parse(fs.readFileSync(FILE, 'utf8'));
  console.log('Using existing wallets.json');
} else {
  const make = () => Array.from(Keypair.generate().secretKey);
  wallets = { business: make(), supplier: make(), scammer: make() };
  fs.writeFileSync(FILE, JSON.stringify(wallets));
  console.log('Created wallets.json');
}

const pub = (k) => Keypair.fromSecretKey(Uint8Array.from(wallets[k])).publicKey;
for (const name of ['business', 'supplier', 'scammer']) {
  console.log(`${name.padEnd(9)} ${pub(name).toBase58()}`);
}

const business = pub('business');
const bal = await conn.getBalance(business);
console.log(`\nBusiness balance: ${bal / LAMPORTS_PER_SOL} SOL`);

if (bal < 0.2 * LAMPORTS_PER_SOL) {
  console.log('Asking the devnet faucet for 1 SOL...');
  try {
    const sig = await conn.requestAirdrop(business, 1 * LAMPORTS_PER_SOL);
    await conn.confirmTransaction(sig, 'confirmed');
    console.log('Airdrop done.');
  } catch (e) {
    console.log('Airdrop refused (the faucet is often rate-limited).');
    console.log(`Get SOL by hand: open https://faucet.solana.com, choose Devnet, paste:\n  ${business.toBase58()}`);
  }
}
