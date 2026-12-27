export const money = (n: number, currency = "MAD") =>
  new Intl.NumberFormat("fr-MA", { style: "currency", currency, minimumFractionDigits: 0, maximumFractionDigits: 2 }).format(n);
