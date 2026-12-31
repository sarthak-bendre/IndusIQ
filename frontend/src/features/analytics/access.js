// Which permissions open each part. The API checks the same ones.
export const CAN_VIEW_SPEND = ['spend.view'];
export const CAN_VIEW_SCORES = ['supplier.view_scores'];
export const CAN_VIEW_IDLE_STOCK = ['stock.view', 'spend.view'];
export const CAN_VIEW_PRICE_INCREASES = ['supplier.view_prices'];
export const CAN_VIEW_REPORTS = [
  ...CAN_VIEW_SPEND,
  ...CAN_VIEW_IDLE_STOCK,
  ...CAN_VIEW_PRICE_INCREASES,
  ...CAN_VIEW_SCORES,
];
