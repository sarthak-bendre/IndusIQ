// Which permissions open each part. The API checks the same ones.
export const CAN_APPROVE = ['requisition.approve', 'requisition.approve_high_value'];
export const CAN_VIEW_REQUISITIONS = ['requisition.create', ...CAN_APPROVE, 'purchase_order.manage'];
// People in the store need to know what will arrive.
export const CAN_VIEW_ORDERS = [...CAN_VIEW_REQUISITIONS, 'stock.move'];
export const CAN_SEE_VALUE = ['supplier.view_prices', ...CAN_APPROVE];
