#!/usr/bin/env python3
"""Check the routed controller's DEF power straps against physical GDS connectivity."""

import argparse
import sys
from pathlib import Path

import klayout.db as kdb

RUN = Path(__file__).resolve().parent / "run"
TOP = "gc_ctrl_top"
SUPPLIES = ("VDD", "VSS")
STRAP_LAYERS = {"met1": 68, "met4": 71, "met5": 72}


def special_routes(path, dbu):
    """Read the explicitly sized SPECIALNETS wires on the GDS database grid."""
    config = kdb.LEFDEFReaderConfiguration()
    config.dbu = dbu
    config.read_lef_with_def = False
    config.produce_routing = False
    config.special_routing_suffix = ".SPECIAL"
    config.net_property_name = "net"
    options = kdb.LoadLayoutOptions()
    options.lefdef_config = config
    # Ordinary signal vias and cell masters need LEFs. Neither supplies a strap.
    options.warn_level = 0
    layout = kdb.Layout()
    layout.read(str(path), options)
    top = layout.cell(TOP)
    if top is None:
        raise ValueError(f"DEF has no design {TOP}")

    routes = {(net, layer): kdb.Region() for net in SUPPLIES for layer in STRAP_LAYERS}
    for layer in STRAP_LAYERS:
        index = layout.find_layer(layer + ".SPECIAL")
        if index is None:
            raise ValueError(f"DEF has no SPECIALNETS routes on {layer}")
        for shape in top.shapes(index).each():
            net = shape.property("net")
            if net in SUPPLIES:
                routes[net, layer].insert(shape.polygon)
        for net in SUPPLIES:
            if routes[net, layer].is_empty():
                raise ValueError(f"DEF has no {net} SPECIALNETS routes on {layer}")
    return routes


def physical_nets(layout, top):
    """Extract from drawn metal and cuts, including all placed cell geometry."""
    extractor = kdb.LayoutToNetlist(top.name, layout.dbu)

    def drawn(layer, datatype):
        region = kdb.Region(top.begin_shapes_rec(layout.layer(layer, datatype)))
        extractor.register(region, f"{layer}/{datatype}")
        return region

    # sky130 li1 through met5 use 67/20 through 72/20. Each n/44 cut
    # joins n/20 to (n+1)/20. There are no implicit connections by net name.
    metals = {layer: drawn(layer, 20) for layer in range(67, 73)}
    for layer, metal in metals.items():
        extractor.connect(metal)
        if layer < 72:
            via = drawn(layer, 44)
            extractor.connect(metal, via)
            extractor.connect(via, metals[layer + 1])
    extractor.extract_netlist()
    return extractor, metals


def supply_nets(layout, top, extractor, met5):
    labels = top.shapes(layout.layer(72, 5))
    nets = {}
    for name in SUPPLIES:
        points = [
            s.text_pos for s in labels.each() if s.is_text() and s.text.string == name
        ]
        if len(points) != 1:
            raise ValueError(
                f"expected one top-level {name} label on 72/5, found {len(points)}"
            )
        net = extractor.probe_net(met5, kdb.Point(points[0]))
        if net is None:
            raise ValueError(f"{name} label on 72/5 touches no met5 conductor")
        nets[name] = net
    if nets["VDD"].cluster_id == nets["VSS"].cluster_id:
        raise ValueError("VDD and VSS labels reach the same conductor")
    return nets


def check(def_path, gds_path):
    layout = kdb.Layout()
    layout.read(str(gds_path))
    top = layout.top_cell()
    if top is None or top.name != TOP:
        raise ValueError(f"expected GDS top cell {TOP}")
    routes = special_routes(def_path, layout.dbu)
    extractor, metals = physical_nets(layout, top)
    nets = supply_nets(layout, top, extractor, metals[72])

    passed = True
    print("supply layer DEF_routes missing_regions unreachable_fragments")
    for (name, layer), expected in routes.items():
        metal = metals[STRAP_LAYERS[layer]]
        reached = extractor.shapes_of_net(nets[name], metal)
        missing = (expected - metal).merged().count()
        unreachable = ((expected & metal) - reached).merged().count()
        print(name, layer, expected.count(), missing, unreachable)
        if missing or unreachable:
            passed = False
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--def", dest="def_path", type=Path, default=RUN / f"{TOP}.def")
    parser.add_argument("--gds", type=Path, default=RUN / f"{TOP}.gds")
    args = parser.parse_args()
    try:
        return 0 if check(args.def_path, args.gds) else 1
    except (ValueError, RuntimeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
