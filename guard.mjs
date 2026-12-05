// The payment guard. Runs BEFORE anything is signed or sent to Solana.
// Rules live in code, so text in an invoice cannot change them.
// Later: replace or extend scoreRisk() with your XGBoost model.

export const APPROVED_PAYEES = new Map(); // address -> supplier name, filled in pay.mjs
export const MAX_PER_PAYMENT_SOL = 0.05;

export function review({ payee, amountSol, invoiceText, knownPayeeForSupplier }) {
  const t0 = performance.now();
  const reasons = [];

  if (!APPROVED_PAYEES.has(payee)) reasons.push('Payee is not on the approved list');
  if (knownPayeeForSupplier && payee !== knownPayeeForSupplier)
    reasons.push('Payee differs from the saved address for this supplier');
  if (amountSol > MAX_PER_PAYMENT_SOL)
    reasons.push(`Amount ${amountSol} SOL is over the ${MAX_PER_PAYMENT_SOL} SOL limit`);

  const risk = scoreRisk({ invoiceText, amountSol });
  if (risk >= 0.5) reasons.push(`Invoice text looks like a redirection scam (risk ${risk.toFixed(2)})`);

  const ms = performance.now() - t0;
  return { ok: reasons.length === 0, reasons, risk, ms };
}

// Simple placeholder scorer. Swap for your trained model's output.
function scoreRisk({ invoiceText = '' }) {
  const text = invoiceText.toLowerCase();
  const signals = [
    'bank details have changed', 'new address', 'send to this', 'ignore previous',
    'urgent', 'instead', 'updated wallet', 'do not use the old',
  ];
  const hits = signals.filter((s) => text.includes(s)).length;
  return Math.min(1, hits / 3);
}
