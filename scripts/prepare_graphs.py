#!/usr/bin/env python3
import argparse
from array import array
from collections import Counter
from itertools import combinations
import json
import math
from pathlib import Path
import shutil
import struct
import sys
import tarfile
from tempfile import TemporaryDirectory
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
SUITESPARSE = {
    "ca-GrQc": 5242,
    "ca-HepTh": 9877,
    "ca-CondMat": 23133,
    "ca-AstroPh": 18772,
    "email-Enron": 36692,
}
ARCHIVE_ROOTS = (
    "https://suitesparse-collection-website.herokuapp.com/MM/SNAP",
    "https://www.cise.ufl.edu/research/sparse/MM/SNAP",
)
RMAT_CASES = [(100, 8), (500, 8), (2000, 8), (10000, 8), (10000, 32)]
SEED = 42


def read_mtx(path):
    with path.open(encoding="utf-8-sig") as file:
        format_info = file.readline().lower().split()
        if (
            format_info[:3] != ["%%matrixmarket", "matrix", "coordinate"]
            or len(format_info) != 5
            or format_info[3] not in {"pattern", "integer", "real", "complex"}
            or format_info[4] not in {"general", "symmetric", "skew-symmetric", "hermitian"}
        ):
            raise ValueError(f"{path}: expected a Matrix Market coordinate matrix")
        rows = (line.split() for line in file if line.strip() and not line.lstrip().startswith("%"))
        n, columns, entries = map(int, next(rows, ()))
        if n != columns or not 0 < n <= 2**32 or entries < 0:
            raise ValueError(f"{path}: invalid dimensions for a square graph")

        edge_set = set()
        values = {"pattern": 0, "integer": 1, "real": 1, "complex": 2}[format_info[3]]
        seen = 0
        for row in rows:
            seen += 1
            if len(row) != 2 + values:
                raise ValueError(f"{path}: invalid coordinate entry {seen}")
            u, v = map(int, row[:2])
            if not (1 <= u <= n and 1 <= v <= n):
                raise ValueError(f"{path}: out-of-range vertex in entry {seen}")
            if u != v and (values == 0 or any(float(weight) != 0 for weight in row[2:])):
                edge_set.add((min(u, v) - 1, max(u, v) - 1))
        if seen != entries:
            raise ValueError(f"{path}: expected {entries} entries, read {seen}")
        return n, sorted(edge_set)


def write_mtx(path, n, edges):
    with path.open("w", encoding="ascii", newline="\n") as file:
        file.write(f"%%MatrixMarket matrix coordinate pattern symmetric\n{n} {n} {len(edges)}\n")
        file.writelines(f"{v + 1} {u + 1}\n" for u, v in edges)


def write_gr(path, n, edges):
    # Galois FileGraph v1 stores cumulative end offsets and 32-bit destinations.
    neighbors = [[] for _ in range(n)]
    for u, v in edges:
        neighbors[u].append(v)
        neighbors[v].append(u)
    offsets = array("Q")
    destinations = array("I")
    for adjacent in neighbors:
        destinations.extend(sorted(adjacent))
        offsets.append(len(destinations))
    if sys.byteorder != "little":
        offsets.byteswap()
        destinations.byteswap()
    with path.open("wb") as file:
        file.write(struct.pack("<4Q", 1, 0, n, len(destinations)))
        offsets.tofile(file)
        destinations.tofile(file)
    # The number of arcs is even because every undirected edge contributes two.


def count_triangles(edges):
    degree = Counter(vertex for edge in edges for vertex in edge)
    forward = {vertex: set() for vertex in degree}
    for u, v in edges:
        if (degree[u], u) > (degree[v], v):
            u, v = v, u
        forward[u].add(v)
    return sum(len(adjacent & forward[v]) for adjacent in forward.values() for v in adjacent)


def prepare_mtx(mtx, output, source, expected=None, expected_vertices=None):
    n, edges = read_mtx(mtx)
    if expected_vertices is not None and n != expected_vertices:
        raise ValueError(f"{mtx}: expected {expected_vertices} vertices, read {n}")
    triangles = count_triangles(edges)
    if expected is not None and triangles != expected:
        raise ValueError(f"{mtx}: reference found {triangles} triangles, expected {expected}")
    output.mkdir(parents=True, exist_ok=True)
    graph = output / f"{mtx.stem}.gr"
    write_gr(graph, n, edges)
    metadata = dict(vertices=n, edges=len(edges), triangles=triangles, source=source)
    with graph.with_suffix(".json").open("w", encoding="utf-8", newline="\n") as file:
        json.dump(metadata, file, indent=2)
        file.write("\n")
    print(f"{graph}: {n} vertices, {len(edges)} edges, {triangles} triangles", flush=True)


def prepare_sanity(output):
    output.mkdir(parents=True, exist_ok=True)
    cases = (
        ("triangle3", 3, list(combinations(range(3), 2)), 1),
        ("path5", 5, [(u, u + 1) for u in range(4)], 0),
        ("clique5", 5, list(combinations(range(5), 2)), 10),
        ("diamond4", 4, [(0, 1), (0, 2), (1, 2), (1, 3), (2, 3)], 2),
        ("disconnected8", 8, [(0, 1), (0, 2), (1, 2), (3, 4), (3, 5), (4, 5), (5, 6)], 2),
    )
    for name, n, edges, expected in cases:
        mtx = output / f"{name}.mtx"
        write_mtx(mtx, n, edges)
        prepare_mtx(mtx, output, "sanity", expected)


def prepare_synthetic(output):
    try:
        import networkit as nk
    except ImportError as error:
        raise ValueError("Install NetworKit 11.2.1 to generate the R-MAT datasets") from error

    output.mkdir(parents=True, exist_ok=True)
    nk.setNumberOfThreads(1)
    for n, edge_factor in RMAT_CASES:
        nk.setSeed(SEED, False)
        scale = math.ceil(math.log2(n))
        graph = nk.generators.RmatGenerator(
            scale, edge_factor, 0.45, 0.15, 0.15, 0.25, reduceNodes=(1 << scale) - n
        ).generate()
        graph.removeSelfLoops()
        graph.removeMultiEdges()
        node_ids = nk.graphtools.getContinuousNodeIds(graph)
        graph = nk.graphtools.getCompactedGraph(graph, node_ids)
        if graph.numberOfNodes() != n:
            raise ValueError(f"R-MAT generated {graph.numberOfNodes()} vertices, expected {n}")
        edges = sorted((min(u, v), max(u, v)) for u, v in graph.iterEdges())
        mtx = output / f"rmat-n{n}-ef{edge_factor}.mtx"
        write_mtx(mtx, n, edges)
        prepare_mtx(mtx, output, f"NetworKit {nk.__version__}, R-MAT, seed={SEED}, edgeFactor={edge_factor}")


def extract_matrix(archive, name, mtx):
    with tarfile.open(archive, "r:gz") as tar:
        member = tar.getmember(f"{name}/{name}.mtx")
        if not member.isfile():
            raise ValueError(f"{member.name} in {archive} must be a regular file")
        with tar.extractfile(member) as source, mtx.open("wb") as target:
            shutil.copyfileobj(source, target)


def prepare_suitesparse(output, archives):
    output.mkdir(parents=True, exist_ok=True)
    archives.mkdir(parents=True, exist_ok=True)
    for name, size in SUITESPARSE.items():
        mtx = output / f"{name}.mtx"
        archive = archives / f"{name}.tar.gz"
        source = f"https://sparse.tamu.edu/SNAP/{name}"
        if mtx.exists():
            prepare_mtx(mtx, output, source, expected_vertices=size)
            continue
        with TemporaryDirectory() as temp:
            staged = Path(temp) / mtx.name
            if archive.exists():
                extract_matrix(archive, name, staged)
            else:
                errors = []
                for root in ARCHIVE_ROOTS:
                    url = f"{root}/{archive.name}"
                    try:
                        with urlopen(url, timeout=20) as response, (Path(temp) / archive.name).open("wb") as file:
                            shutil.copyfileobj(response, file)
                        extract_matrix(file.name, name, staged)
                        break
                    except (OSError, tarfile.TarError, KeyError) as error:
                        errors.append(f"{url}: {error}")
                else:
                    raise ValueError("\n".join(errors))
            prepare_mtx(staged, output, source, expected_vertices=size)
            pending = mtx.with_suffix(".mtx.part")
            shutil.copyfile(staged, pending)
            pending.replace(mtx)


def main():
    parser = argparse.ArgumentParser(description="Prepare symmetric Galois graphs and reference counts")
    parser.add_argument("--root", type=Path, default=ROOT / "graphs")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sanity")
    commands.add_parser("synthetic")
    suitesparse = commands.add_parser("suitesparse")
    suitesparse.add_argument("--archives", type=Path, default=ROOT / ".work" / "downloads")
    convert = commands.add_parser("convert")
    convert.add_argument("matrices", type=Path, nargs="+")
    reference = commands.add_parser("reference")
    reference.add_argument("matrix", type=Path)
    args = parser.parse_args()

    try:
        if args.command == "sanity":
            prepare_sanity(args.root / "sanity")
        elif args.command == "synthetic":
            prepare_synthetic(args.root / "synthetic")
        elif args.command == "suitesparse":
            prepare_suitesparse(args.root / "suitesparse", args.archives)
        elif args.command == "convert":
            for mtx in args.matrices:
                prepare_mtx(mtx, args.root / "custom", str(mtx))
        else:
            n, edges = read_mtx(args.matrix)
            print(f"{n} vertices, {len(edges)} edges, {count_triangles(edges)} triangles")
    except (OSError, ValueError, tarfile.TarError, KeyError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
