import type { ReactElement } from "react";

import type { ItemView, OrderView } from "@/client/types.gen";
import { compact, dayLabel } from "@/lib/format";

function Arrival({ order }: { order: OrderView }): ReactElement {
  const moved = order.what_if_arrival_date !== order.arrival_date;
  return (
    <td>
      {dayLabel(order.what_if_arrival_date)}
      {moved && <span className="wasv">{dayLabel(order.arrival_date)}</span>}
    </td>
  );
}

function Counted({ order }: { order: OrderView }): ReactElement {
  if (order.what_if_counted) {
    return <td className="left">Counted{order.counted ? "" : " in your what-if"}</td>;
  }
  return (
    <td className="left muted">
      Not counted{order.counted ? ": left out in your what-if" : `: ${order.reason.toLowerCase()}`}
    </td>
  );
}

/** The orders behind the supply, and why some do not count. */
export function OrdersTable({ item }: { item: ItemView }): ReactElement {
  if (item.orders.length === 0) {
    return <div className="state">No orders for this item.</div>;
  }
  return (
    <table>
      <thead>
        <tr>
          <th>Arrives</th>
          <th className="left">Order</th>
          <th className="left">Status</th>
          <th>Quantity</th>
          <th className="left">In the projection</th>
        </tr>
      </thead>
      <tbody>
        {item.orders.map((order) => (
          <tr key={order.key}>
            <Arrival order={order} />
            <td className="left">{order.order_id}</td>
            <td className="left">
              <span className={order.counted ? "stage" : "stage off"}>{order.status_group}</span>
            </td>
            <td>{compact(order.qty)}</td>
            <Counted order={order} />
          </tr>
        ))}
      </tbody>
    </table>
  );
}
