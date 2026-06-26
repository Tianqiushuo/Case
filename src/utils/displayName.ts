/** 客户名原样展示（与数据库字段一致，不做裁剪或推断）。 */
export function displayCustomerName(name: string | null | undefined): string {
  return (name || '').trim()
}
