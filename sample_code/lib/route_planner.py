import geopandas as gpd
import networkx as nx
from shapely.geometry import Point, LineString
from scipy.spatial import cKDTree
import numpy as np

class RoutePlanner:
    def __init__(self, geojson_path):
        self.gdf = gpd.read_file(geojson_path)
        self.graph = self._create_graph()
        self.node_points, self.node_ids = self._get_nodes_for_kdtree()
        if self.node_points.size > 0:
            self.kdtree = cKDTree(self.node_points)
        else:
            self.kdtree = None


    def _create_graph(self):
        G = nx.Graph()
        for index, row in self.gdf.iterrows():
            line = row.geometry
            if isinstance(line, LineString):
                for i in range(len(line.coords) - 1):
                    p1 = tuple(line.coords[i])
                    p2 = tuple(line.coords[i+1])
                    distance = Point(p1).distance(Point(p2))
                    G.add_edge(p1, p2, weight=distance)
        return G

    def _get_nodes_for_kdtree(self):
        if not self.graph.nodes:
            return [], []
        nodes = list(self.graph.nodes)
        points = np.array(nodes)
        return points, nodes

    def _find_nearest_node(self, point):
        if self.kdtree is None:
            return None
        dist, idx = self.kdtree.query(point)
        return self.node_ids[idx]

    def find_shortest_path(self, start_coord, end_coord):
        start_node = self._find_nearest_node(start_coord)
        end_node = self._find_nearest_node(end_coord)

        if start_node is None or end_node is None:
            print("Could not find nearest nodes for start or end coordinates.")
            return None

        try:
            path_raw = nx.dijkstra_path(self.graph, source=start_node, target=end_node, weight='weight')
            print(f"Raw path: {path_raw}")
            # If the path is very short, don't filter it.
            if len(path_raw) < 2:
                print(f"len <2 path: {path_raw}")
                return path_raw

            # Filter out waypoints too close to the start
            start_point = Point(start_coord)
            # The loop iterates from the first waypoint (index 0) to the last.
            # 'i' will range from 0 to len(path_raw) - 1.
            for i in range(len(path_raw)):
                waypoint = path_raw[i]
                # Check if the waypoint is far enough from the start or if it's one of the last two points.
                if start_point.distance(Point(waypoint)) >= 300 or (len(path_raw) - i) < 2:
                    return path_raw[i:] # Return the rest of the path

            # If all waypoints are too close, it means we are at the destination
            return None
            
        except nx.NetworkXNoPath:
            print(f"No path found between {start_node} and {end_node}")
            return None

if __name__ == '__main__':
    # Example usage
    planner = RoutePlanner('city_map_280x260.geojson')
    if planner.graph.number_of_nodes() > 0:
        start = (150.5, 200.3) # Example truck position
        end = (2354.2, 1256.8)   # Example package pickup
        
        # The coordinates in the example are way outside the bounds of the map.
        # Let's use coordinates that are more likely to be on the map.
        # We can get some from the graph nodes.
        if planner.node_ids:
            start = planner.node_ids[0]
            end = planner.node_ids[-1]

            print(f"Finding path from {start} to {end}")
            route = planner.find_shortest_path(start, end)
            if route:
                print("Route found:")
                print(route)
            else:
                print("Could not find a route.")
        else:
            print("No nodes in graph to test pathfinding.")
    else:
        print("Graph is empty. Check the GeoJSON file.")
