/** Display decimal quantities without losing precision or changing API values. */
export function formatQuantity(value: string | number): string {
  const text = String(value);
  if (!/^[+-]?\d+(?:\.\d+)?$/.test(text) || !text.includes('.')) return text;
  return text.replace(/0+$/, '').replace(/\.$/, '');
}

/** Clean only known system-generated stock messages, not free-text notes or labels. */
export function formatStockMessage(message: string): string {
  return message
    .replace(/(Insufficient eligible stock: )([+-]?\d+(?:\.\d+)?)( available, )([+-]?\d+(?:\.\d+)?)( required)/g,
      (_match, prefix: string, available: string, separator: string, required: string, suffix: string) =>
        prefix + formatQuantity(available) + separator + formatQuantity(required) + suffix)
    .replace(/(: )([+-]?\d+(?:\.\d+)?)( [^\n:]+ eligible stock\.)$/,
      (_match, prefix: string, amount: string, suffix: string) => prefix + formatQuantity(amount) + suffix);
}
