// Which permissions open each part. The API checks the same ones.
export const CAN_APPROVE = ['requisition.approve', 'requisition.approve_high_value'];
export const CAN_VIEW_REQUISITIONS = ['requisition.create', ...CAN_APPROVE, 'purchase_order.manage'];
export const CAN_SEE_VALUE = ['supplier.view_prices', ...CAN_APPROVE];
