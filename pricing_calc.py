#!/usr/bin/env python3
"""One-Time Sale Pricing Expert v4 — calculator. Fees are YOUR inputs; verify
current platform rates yourself. Not tax or legal advice. Stdlib only, no
network, no keys."""
import argparse
import math
from decimal import Decimal, ROUND_FLOOR


def _check_fraction(name, value, allow_one=False):
    ok = 0 <= value <= 1 if allow_one else 0 <= value < 1
    if not ok:
        bound = "0 to 1" if allow_one else "0 to <1"
        raise ValueError(f"{name} must be a fraction {bound} (e.g. 0.10 for 10%), got {value}")


def _check_non_negative(name, value):
    if value < 0:
        raise ValueError(f"{name} must be >= 0, got {value}")


def _check_positive(name, value):
    if value <= 0:
        raise ValueError(f"{name} must be > 0, got {value}")


def net_per_sale(price, fee_pct, fixed_fee, tax_rate=0.0, tax_included=False):
    _check_positive("price", price)
    _check_fraction("fee_pct", fee_pct)
    _check_non_negative("fixed_fee", fixed_fee)
    _check_non_negative("tax_rate", tax_rate)
    base = price / (1 + tax_rate) if tax_included else price
    return base * (1 - fee_pct) - fixed_fee


def expected_net(net, refund_pct, refund_fee=0.0):
    _check_fraction("refund_pct", refund_pct, allow_one=True)
    _check_non_negative("refund_fee", refund_fee)
    return net * (1 - refund_pct) - refund_fee * refund_pct


def break_even_units(fixed_costs, exp_net):
    _check_non_negative("fixed_costs", fixed_costs)
    if exp_net <= 0:
        return None
    return math.ceil(fixed_costs / exp_net)


def price_needed(fixed_costs, units, fee_pct, fixed_fee, refund_pct,
                 refund_fee=0.0, tax_rate=0.0, tax_included=False):
    """Shown price whose expected net per sale recovers fixed_costs in
    `units` sales. Exact inverse of net_per_sale + expected_net:
    expected = ((base*(1-fee) - fixed_fee) * (1-refund) - refund_fee*refund)
    """
    _check_non_negative("fixed_costs", fixed_costs)
    _check_positive("units", units)
    _check_fraction("fee_pct", fee_pct)
    _check_non_negative("fixed_fee", fixed_fee)
    _check_fraction("refund_pct", refund_pct)
    _check_non_negative("refund_fee", refund_fee)
    _check_non_negative("tax_rate", tax_rate)
    target_net = ((fixed_costs / units) + refund_fee * refund_pct) / (1 - refund_pct)
    base = (target_net + fixed_fee) / (1 - fee_pct)
    return base * (1 + tax_rate) if tax_included else base


def bundle_discount(bundle_price, singles):
    _check_non_negative("bundle_price", bundle_price)
    if not singles:
        raise ValueError("singles must not be empty")
    for s in singles:
        _check_positive("each single price", s)
    total = sum(singles)
    if total <= 0:
        raise ValueError("sum of singles must be > 0")
    return 1 - bundle_price / total


def country_price(base_price, fx_rate, ppp_factor=1.0, round_to=0.99):
    """Local shown price from a base price. fx_rate = local units per 1 base
    unit (YOU supply it, with its date). ppp_factor <1 lowers the price for
    lower purchasing power; >1 raises it. Rounds UP to the next x.round_to
    price point (.99 / .95 / 0 for whole units) so rounding never eats the
    margin silently. Decimal arithmetic avoids binary float surprises
    (e.g. a raw 1.99 must stay 1.99, never jump to 2.99)."""
    _check_positive("base_price", base_price)
    _check_positive("fx_rate", fx_rate)
    _check_positive("ppp_factor", ppp_factor)
    if not 0 <= round_to < 1:
        raise ValueError(f"round_to must be 0 <= round_to < 1 (0, 0.95 or 0.99), got {round_to}")
    raw = Decimal(str(base_price)) * Decimal(str(fx_rate)) * Decimal(str(ppp_factor))
    ending = Decimal(str(round_to))
    whole = raw.to_integral_value(rounding=ROUND_FLOOR)
    candidate = whole + ending
    if candidate < raw:
        candidate = whole + 1 + ending
    return float(round(candidate, 2))


def price_decision(net_ok, competitors_checked, proof_sales, proof_target,
                   refund_pct, refund_limit=0.10, support_ok=True,
                   is_live=False, proof_waived=False):
    """Explicit PUBLISH / WAIT / ROLLBACK. Rollback beats publish: a live
    price whose net died (tax/fee change), with refunds over the limit, or
    with support drowning goes back first."""
    decision, _reason = decision_with_reason(
        net_ok, competitors_checked, proof_sales, proof_target, refund_pct,
        refund_limit=refund_limit, support_ok=support_ok, is_live=is_live,
        proof_waived=proof_waived)
    return decision


def decision_with_reason(net_ok, competitors_checked, proof_sales, proof_target,
                         refund_pct, refund_limit=0.10, support_ok=True,
                         is_live=False, proof_waived=False, fx_dated=True):
    _check_non_negative("proof_sales", proof_sales)
    _check_non_negative("proof_target", proof_target)
    _check_fraction("refund_pct", refund_pct, allow_one=True)
    _check_fraction("refund_limit", refund_limit, allow_one=True)
    if refund_pct > refund_limit:
        return "ROLLBACK", f"refund rate {refund_pct:.0%} over limit {refund_limit:.0%}"
    if not support_ok:
        return "ROLLBACK", "support drowning"
    if is_live and not net_ok:
        return "ROLLBACK", "live price net no longer positive (tax/fee change?)"
    missing = []
    if not net_ok:
        missing.append("positive net")
    if not competitors_checked:
        missing.append("competitors checked today")
    if not fx_dated:
        missing.append("fx date")
    if not proof_waived and proof_sales < proof_target:
        missing.append(f"proof_sales {proof_sales} < {proof_target}")
    if missing:
        return "WAIT", "missing: " + ", ".join(missing)
    if proof_waived and proof_sales < proof_target:
        return "PUBLISH", "all checks pass; proof target waived by owner"
    return "PUBLISH", "all checks pass"


def main(argv=None):
    a = argparse.ArgumentParser(description="One-time sale pricing calculator (v4).")
    a.add_argument("--price", type=float, required=True)
    a.add_argument("--fee-pct", type=float, default=0.10, help="assumption, verify")
    a.add_argument("--fixed-fee", type=float, default=0.50)
    a.add_argument("--tax-rate", type=float, default=0.0)
    a.add_argument("--tax-included", action="store_true")
    a.add_argument("--refund-pct", type=float, default=0.05)
    a.add_argument("--refund-fee", type=float, default=0.0,
                   help="extra fee charged per refund, if any")
    a.add_argument("--refund-limit", type=float, default=0.10)
    a.add_argument("--fixed-costs", type=float, default=500.0)
    a.add_argument("--target-units", type=int, default=None,
                   help="also print the price needed to recover fixed costs in this many sales")
    a.add_argument("--launch-off", type=float, default=0.30)
    a.add_argument("--fx", type=float, default=None,
                   help="local units per 1 base unit — you supply it, with --fx-date")
    a.add_argument("--fx-date", type=str, default=None,
                   help="date of the fx rate, e.g. 2026-12-25")
    a.add_argument("--ppp", type=float, default=1.0, help="purchasing-power factor, e.g. 0.6")
    a.add_argument("--round-to", type=float, default=0.99,
                   help="local price ending: 0.99, 0.95 or 0 for whole units")
    a.add_argument("--local-fee-pct", type=float, default=None,
                   help="local platform fee fraction (default: same as --fee-pct)")
    a.add_argument("--local-fixed-fee", type=float, default=None,
                   help="local fixed fee per sale (default: same as --fixed-fee)")
    a.add_argument("--local-tax-rate", type=float, default=0.0)
    a.add_argument("--local-tax-included", action="store_true")
    a.add_argument("--bundle-price", type=float, default=None)
    a.add_argument("--singles", type=float, nargs="+", default=None,
                   help="single prices, e.g. --singles 19 19 19")
    a.add_argument("--proof-sales", type=int, default=0)
    a.add_argument("--proof-target", type=int, default=10)
    a.add_argument("--proof-waived", action="store_true",
                   help="owner waived the proof target in writing")
    a.add_argument("--competitors-checked", action="store_true")
    a.add_argument("--live", action="store_true", help="this price is already published")
    a.add_argument("--support-drowning", action="store_true")
    x = a.parse_args()

    try:
        for name in ("fee_pct", "refund_pct", "launch_off"):
            _check_fraction(f"--{name.replace('_', '-')}", getattr(x, name))
        _check_fraction("--refund-limit", x.refund_limit, allow_one=True)
        if x.local_fee_pct is not None:
            _check_fraction("--local-fee-pct", x.local_fee_pct)
        _check_positive("--price", x.price)
        _check_non_negative("--fixed-fee", x.fixed_fee)
        _check_non_negative("--fixed-costs", x.fixed_costs)
        _check_non_negative("--tax-rate", x.tax_rate)
        _check_non_negative("--local-tax-rate", x.local_tax_rate)
        _check_non_negative("--refund-fee", x.refund_fee)
        _check_non_negative("--proof-sales", x.proof_sales)
        _check_non_negative("--proof-target", x.proof_target)
        if x.fx is not None:
            _check_positive("--fx", x.fx)
            _check_positive("--ppp", x.ppp)
            if not 0 <= x.round_to < 1:
                raise ValueError(f"--round-to must be 0 <= round_to < 1 (0, 0.95 or 0.99), got {x.round_to}")
        if x.target_units is not None:
            _check_positive("--target-units", x.target_units)
        if (x.bundle_price is None) != (x.singles is None):
            raise ValueError("--bundle-price and --singles go together")

        net = net_per_sale(x.price, x.fee_pct, x.fixed_fee, x.tax_rate, x.tax_included)
        exp = expected_net(net, x.refund_pct, x.refund_fee)
        print(f"Regular {x.price:.2f}  net/sale {net:.2f}  expected (refunds) {exp:.2f}")
        print(f"Break-even on {x.fixed_costs:.2f}: {break_even_units(x.fixed_costs, exp)} sales"
              f"  | 2x costs: {break_even_units(2 * x.fixed_costs, exp)} sales"
              f"  | 5x costs: {break_even_units(5 * x.fixed_costs, exp)} sales")
        if x.target_units is not None:
            needed = price_needed(x.fixed_costs, x.target_units, x.fee_pct,
                                  x.fixed_fee, x.refund_pct, x.refund_fee,
                                  x.tax_rate, x.tax_included)
            print(f"Price needed to recover {x.fixed_costs:.2f} in {x.target_units} sales: {needed:.2f}")

        launch = round(x.price * (1 - x.launch_off), 2)
        lnet = net_per_sale(launch, x.fee_pct, x.fixed_fee, x.tax_rate, x.tax_included)
        lexp = expected_net(lnet, x.refund_pct, x.refund_fee)
        print(f"Launch -{x.launch_off:.0%} = {launch:.2f}  net/sale {lnet:.2f}"
              f"  expected (refunds) {lexp:.2f}"
              f"  break-even {break_even_units(x.fixed_costs, lexp)} sales")

        if x.fx is not None:
            local = country_price(x.price, x.fx, x.ppp, x.round_to)
            local_fee = x.fee_pct if x.local_fee_pct is None else x.local_fee_pct
            local_fixed = x.fixed_fee if x.local_fixed_fee is None else x.local_fixed_fee
            _check_non_negative("--local-fixed-fee", local_fixed)
            lnet_local = net_per_sale(local, local_fee, local_fixed,
                                      x.local_tax_rate, x.local_tax_included)
            lexp_local = expected_net(lnet_local, x.refund_pct, x.refund_fee)
            date_note = f"fx dated {x.fx_date}" if x.fx_date else "fx date MISSING — supply --fx-date"
            print(f"Country price (fx {x.fx}, ppp {x.ppp}, ending {x.round_to:g}, {date_note}): "
                  f"{local:.2f} local  net/sale {lnet_local:.2f}  expected (refunds) {lexp_local:.2f}")
            local_base = local / (1 + x.local_tax_rate) if x.local_tax_included else local
            fee_share = (local_base * local_fee + local_fixed) / local if local > 0 else 0
            if fee_share > 0.25:
                print(f"WARNING FEE-FRAGILE: local fees take {fee_share:.0%} of the local price (>25%) — bundle or raise.")

        if x.bundle_price is not None:
            discount = bundle_discount(x.bundle_price, x.singles)
            bnet = net_per_sale(x.bundle_price, x.fee_pct, x.fixed_fee, x.tax_rate, x.tax_included)
            bexp = expected_net(bnet, x.refund_pct, x.refund_fee)
            single_exps = [expected_net(net_per_sale(s, x.fee_pct, x.fixed_fee,
                                                     x.tax_rate, x.tax_included),
                                        x.refund_pct, x.refund_fee) for s in x.singles]
            two_singles = 2 * max(single_exps)
            verdict = "PASS" if bexp > two_singles else "FAIL"
            print(f"Bundle {x.bundle_price:.2f} vs singles {x.singles}: {discount:.1%} off"
                  f"  bundle expected net {bexp:.2f}")
            print(f"Cannibalisation check: bundle {bexp:.2f} vs 2x best single net {two_singles:.2f} -> {verdict}")

        decision, reason = decision_with_reason(
            exp > 0, x.competitors_checked, x.proof_sales, x.proof_target,
            x.refund_pct, refund_limit=x.refund_limit,
            support_ok=not x.support_drowning, is_live=x.live,
            proof_waived=x.proof_waived,
            fx_dated=(x.fx is None or bool(x.fx_date)))
        print(f"Decision: {decision} — {reason}")
    except ValueError as e:
        a.error(str(e))


if __name__ == "__main__":
    main()
