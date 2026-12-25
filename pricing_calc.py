#!/usr/bin/env python3
"""One-Time Sale Pricing Expert — calculator. Fees are YOUR inputs; verify
current platform rates yourself. Not tax or legal advice."""
import argparse, math

def net_per_sale(price, fee_pct, fixed_fee, tax_rate=0.0, tax_included=False):
    base = price / (1 + tax_rate) if tax_included else price
    return base * (1 - fee_pct) - fixed_fee

def expected_net(net, refund_pct, refund_fee=0.0):
    return net * (1 - refund_pct) - refund_fee * refund_pct

def break_even_units(fixed_costs, exp_net):
    if exp_net <= 0: return None
    return math.ceil(fixed_costs / exp_net)

def price_needed(fixed_costs, units, fee_pct, fixed_fee, refund_pct):
    return ((fixed_costs / units) + fixed_fee) / ((1 - fee_pct) * (1 - refund_pct))

def bundle_discount(bundle_price, singles):
    return 1 - bundle_price / sum(singles)

def country_price(base_price, fx_rate, ppp_factor=1.0, round_to=0.99):
    """Local shown price from a base price. fx_rate = local units per 1 base
    unit (YOU supply it, with its date). ppp_factor <1 lowers the price for
    lower purchasing power; >1 raises it. Rounds UP to the next x.round_to
    price point (e.g. .99) so rounding never eats the margin silently."""
    raw = base_price * fx_rate * ppp_factor
    whole = math.floor(raw)
    candidate = whole + round_to
    if candidate < raw:
        candidate = whole + 1 + round_to
    return round(candidate, 2)

def price_decision(net_ok, competitors_checked, proof_sales, proof_target,
                   refund_pct, refund_limit=0.10, support_ok=True):
    """Explicit PUBLISH / WAIT / ROLLBACK. Rollback beats publish: a live
    price with refunds over the limit or support drowning goes back first."""
    if refund_pct > refund_limit or not support_ok:
        return "ROLLBACK"
    if net_ok and competitors_checked and proof_sales >= proof_target:
        return "PUBLISH"
    return "WAIT"

if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--price", type=float, required=True)
    a.add_argument("--fee-pct", type=float, default=0.10, help="assumption, verify")
    a.add_argument("--fixed-fee", type=float, default=0.50)
    a.add_argument("--tax-rate", type=float, default=0.0)
    a.add_argument("--tax-included", action="store_true")
    a.add_argument("--refund-pct", type=float, default=0.05)
    a.add_argument("--fixed-costs", type=float, default=500.0)
    a.add_argument("--launch-off", type=float, default=0.30)
    a.add_argument("--fx", type=float, default=None, help="local units per 1 base unit, with date — you supply it")
    a.add_argument("--ppp", type=float, default=1.0, help="purchasing-power factor, e.g. 0.6")
    a.add_argument("--proof-sales", type=int, default=0)
    a.add_argument("--proof-target", type=int, default=10)
    a.add_argument("--competitors-checked", action="store_true")
    x = a.parse_args()
    for name in ("fee_pct","tax_rate","refund_pct","launch_off"):
        v=getattr(x,name)
        if not 0 <= v < 1:
            a.error(f"--{name.replace('_','-')} must be a fraction 0 to <1 (e.g. 0.10 for 10%), got {v}")
    if x.price <= 0 or x.fixed_fee < 0 or x.fixed_costs < 0:
        a.error("price must be >0; fees/costs must be >=0")
    net = net_per_sale(x.price, x.fee_pct, x.fixed_fee, x.tax_rate, x.tax_included)
    exp = expected_net(net, x.refund_pct)
    launch = round(x.price * (1 - x.launch_off), 2)
    lnet = net_per_sale(launch, x.fee_pct, x.fixed_fee, x.tax_rate, x.tax_included)
    print(f"Regular {x.price:.2f}  net/sale {net:.2f}  expected (refunds) {exp:.2f}")
    print(f"Break-even on {x.fixed_costs:.2f}: {break_even_units(x.fixed_costs, exp)} sales")
    print(f"Launch -{x.launch_off:.0%} = {launch:.2f}  net/sale {lnet:.2f}")
    if x.fx:
        print(f"Country price (fx {x.fx}, ppp {x.ppp}): "
              f"{country_price(x.price, x.fx, x.ppp):.2f} local")
    print("Decision:", price_decision(exp > 0, x.competitors_checked,
          x.proof_sales, x.proof_target, x.refund_pct))
