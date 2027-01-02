extends RefCounted
## The local car of each city. A car is a list of numbers: how its body runs from nose to tail, its cabin, its lamps
## and its paint. Its body is bent by car.gd. Here the cabin gets real windows, and seats to look at through them.

const Solids := preload("res://themes/sideshow/solids.gd")
const Car := preload("res://themes/sideshow/car.gd")
const Kitten := preload("res://themes/sideshow/kitten.gd")
const NONE := 99.0
const CREAM := Color(0.86, 0.80, 0.66)

## half, axles, edge, top, low, wide, sleek, roll: see car.gd.
## roof: [half its size, its middle, how far the windscreen leans, how far the back window does, how round (9 is a box)].
## posts: of the side windows, from -1 to 1: where the glass starts, the post between, where it ends.
## hole: what is cut out of the body for the cabin, as [from z, to z]. bed: the same for a load bed.
## doors: where their gaps are: front, middle (NONE for two doors), back, and how low they reach.
## lamps, tails: [x, y, radius] or [x, y, half width, half height], for one side.
## grille: [y, half width, half height, "bars" | "slats" | "mesh"].
## bumper: [y, thickness, "chrome" | "black" | "body"].
## second: another color, and over what: "roof", "doors", "ends" (all but the doors), "low" (below `split`).
## crew: how many sit in front, how many behind, in the windows, in the bed or through the roof, and on the deck.
const KINDS := {
	lada = {half = Vector2(0.83, 2.07), axles = Vector2(-1.26, 1.17), edge = 13.0, sleek = 0.0, roll = 0.305, rhd = false,
		top = [[-2.1, 0.80], [-1.9, 0.83], [-0.85, 0.92], [0.0, 0.93], [1.3, 0.93], [2.1, 0.89]], low = [[-2.1, 0.25], [0.0, 0.20], [2.1, 0.27]], wide = [[-2.1, 0.97], [0.0, 1.0], [2.1, 0.97]],
		roof = [Vector3(0.70, 0.265, 1.13), Vector3(0, 1.17, 0.27), 0.42, 0.36, 11.0], posts = [-0.84, 0.06, 0.80], hole = [-0.72, 1.22], doors = [-0.72, 0.28, 1.10, 0.27],
		lamps = [[0.585, 0.645, 0.165, 0.088]], grille = [0.655, 0.335, 0.125, "bars"], tails = [[0.60, 0.69, 0.185, 0.085]], bumper = [0.43, 0.050, "chrome"], strip = 0.60,
		paint = Color(0.30, 0.012, 0.022), wheel = ["steel", Color(0.60, 0.61, 0.64)], crew = [2, 3, 2, 0, 0], extras = ["pine", "rose", "rug"], pipes = [-0.45]},
	mustang = {half = Vector2(0.93, 2.33), axles = Vector2(-1.42, 1.33), edge = 7.5, sleek = 0.45, roll = 0.335, rhd = false,
		top = [[-2.4, 0.82], [-2.0, 0.87], [-0.8, 0.96], [0.3, 0.97], [1.3, 1.01], [2.4, 0.95]], low = [[-2.4, 0.24], [0.0, 0.17], [2.4, 0.28]], wide = [[-2.4, 0.95], [-1.4, 0.99], [0.0, 0.97], [1.3, 1.0], [2.4, 0.94]],
		roof = [Vector3(0.71, 0.215, 1.34), Vector3(0, 1.15, 0.66), 0.62, 1.02, 9.0], posts = [-0.80, 0.02, 0.24], hole = [-0.55, 1.45], doors = [-0.62, NONE, 0.66, 0.27],
		lamps = [[0.735, 0.665, 0.088]], grille = [0.655, 0.60, 0.115, "mesh"], tails = [[0.46, 0.74, 0.035, 0.085], [0.58, 0.74, 0.035, 0.085], [0.70, 0.74, 0.035, 0.085]], bumper = [0.47, 0.040, "chrome"],
		paint = Color(0.010, 0.105, 0.050), wheel = ["five", Color(0.50, 0.51, 0.54)], crew = [2, 2, 2, 0, 1], pipes = [-0.5, 0.5]},
	ds = {half = Vector2(0.91, 2.42), axles = Vector2(-1.52, 1.58), edge = 4.6, sleek = 0.25, roll = 0.345, skirts = true, rhd = false,
		top = [[-2.5, 0.64], [-2.1, 0.76], [-1.3, 0.88], [-0.6, 0.97], [0.6, 0.98], [1.6, 0.94], [2.5, 0.76]], low = [[-2.5, 0.28], [-1.9, 0.18], [0.0, 0.16], [2.5, 0.34]], wide = [[-2.5, 0.88], [-1.4, 1.0], [0.0, 0.99], [1.5, 0.92], [2.5, 0.78]],
		roof = [Vector3(0.69, 0.245, 1.34), Vector3(0, 1.19, 0.36), 0.66, 0.72, 6.5], posts = [-0.84, 0.00, 0.72], hole = [-0.66, 1.30], doors = [-0.72, 0.26, 1.16, 0.24],
		lamps = [[0.62, 0.63, 0.095], [0.40, 0.60, 0.070]], tails = [[0.52, 0.66, 0.060]], bumper = [0.40, 0.036, "chrome"],
		paint = Color(0.24, 0.006, 0.030), second = Color(0.84, 0.81, 0.70), over = "roof", wheel = ["cap", Color(0.80, 0.82, 0.85)], crew = [2, 3, 2, 0, 0], pipes = [-0.4]},
	mini = {half = Vector2(0.78, 1.64), axles = Vector2(-1.07, 1.07), edge = 6.0, sleek = 0.0, roll = 0.275, rhd = true,
		top = [[-1.7, 0.80], [-1.3, 0.86], [-0.7, 0.92], [0.9, 0.92], [1.7, 0.84]], low = [[-1.7, 0.24], [0.0, 0.18], [1.7, 0.26]], wide = [[-1.7, 0.93], [0.0, 1.0], [1.7, 0.94]],
		roof = [Vector3(0.63, 0.26, 1.04), Vector3(0, 1.16, 0.36), 0.34, 0.32, 8.0], posts = [-0.84, 0.02, 0.82], hole = [-0.56, 1.22], doors = [-0.60, NONE, 0.42, 0.26],
		lamps = [[0.555, 0.645, 0.105]], grille = [0.60, 0.32, 0.105, "slats"], tails = [[0.60, 0.62, 0.045, 0.095]], bumper = [0.37, 0.030, "chrome"],
		paint = Color(0.52, 0.010, 0.016), second = Color(0.86, 0.86, 0.84), over = "roof", stripes = 0.28, wheel = ["five", Color(0.85, 0.86, 0.88)], crew = [2, 2, 2, 0, 1], extras = ["jack"], pipes = [0.0]},
	impala = {half = Vector2(1.00, 2.64), axles = Vector2(-1.55, 1.50), edge = 12.0, sleek = 0.1, roll = 0.33, rhd = false, open = true, hops = true,
		top = [[-2.7, 0.82], [-1.5, 0.89], [-0.6, 0.93], [1.2, 0.95], [2.7, 0.89]], low = [[-2.7, 0.25], [0.0, 0.17], [2.7, 0.27]], wide = [[-2.7, 0.98], [0.0, 1.0], [2.7, 0.97]],
		hole = [-0.56, 1.44], doors = [-0.58, NONE, 0.68, 0.24],
		lamps = [[0.80, 0.66, 0.078], [0.61, 0.66, 0.078]], grille = [0.66, 0.48, 0.075, "slats"], tails = [[0.40, 0.68, 0.060], [0.57, 0.68, 0.060], [0.74, 0.68, 0.060]], bumper = [0.43, 0.055, "chrome"], strip = 0.66,
		paint = Color(0.80, 0.16, 0.0), flip = Color(0.55, 0.0, 0.30), candy = 1.0, wheel = ["wire", Color(0.95, 0.72, 0.26)], white = true, crew = [2, 2, 0, 0, 3], pipes = [-0.6, 0.6]},
	patrol = {half = Vector2(0.99, 2.72), axles = Vector2(-1.62, 1.50), edge = 11.0, sleek = 0.1, roll = 0.345, rhd = false,
		top = [[-2.8, 0.85], [-1.6, 0.91], [-0.8, 0.95], [1.4, 0.96], [2.8, 0.89]], low = [[-2.8, 0.27], [0.0, 0.20], [2.8, 0.29]], wide = [[-2.8, 0.97], [0.0, 1.0], [2.8, 0.96]],
		roof = [Vector3(0.79, 0.235, 1.26), Vector3(0, 1.175, 0.36), 0.58, 0.50, 9.0], posts = [-0.84, 0.04, 0.72], hole = [-0.74, 1.36], doors = [-0.78, 0.34, 1.22, 0.28],
		lamps = [[0.80, 0.66, 0.078], [0.61, 0.66, 0.078]], grille = [0.66, 0.46, 0.095, "mesh"], tails = [[0.66, 0.66, 0.20, 0.055]], bumper = [0.44, 0.055, "chrome"],
		paint = Color(0.012, 0.012, 0.016), second = Color(0.80, 0.80, 0.78), over = "doors", wheel = ["steel", Color(0.10, 0.10, 0.11)], crew = [2, 3, 2, 0, 0], extras = ["horn"], pipes = [0.55]},
	trueno = {half = Vector2(0.84, 2.11), axles = Vector2(-1.20, 1.20), edge = 10.0, sleek = 0.1, roll = 0.305, rhd = true,
		top = [[-2.2, 0.68], [-1.9, 0.73], [-0.8, 0.88], [0.0, 0.90], [1.3, 0.93], [2.2, 0.92]], low = [[-2.2, 0.20], [0.0, 0.16], [2.2, 0.26]], wide = [[-2.2, 0.95], [0.0, 1.0], [2.2, 0.96]],
		roof = [Vector3(0.685, 0.235, 1.28), Vector3(0, 1.12, 0.58), 0.60, 0.86, 9.0], posts = [-0.80, 0.00, 0.44], hole = [-0.58, 1.40], doors = [-0.62, NONE, 0.60, 0.22],
		tails = [[0.57, 0.70, 0.215, 0.070]], bumper = [0.40, 0.065, "black"],
		paint = Color(0.84, 0.84, 0.82), second = Color(0.012, 0.012, 0.014), over = "low", split = 0.49, wheel = ["eight", Color(0.035, 0.035, 0.04)], crew = [2, 2, 2, 0, 1], extras = ["popups", "tofu", "lip"], pipes = [-0.5]},
	passat = {half = Vector2(0.85, 2.18), axles = Vector2(-1.28, 1.24), edge = 11.0, sleek = 0.0, roll = 0.31, rhd = false,
		top = [[-2.2, 0.80], [-1.9, 0.84], [-0.8, 0.94], [1.3, 0.95], [2.2, 0.91]], low = [[-2.2, 0.25], [0.0, 0.20], [2.2, 0.27]], wide = [[-2.2, 0.96], [0.0, 1.0], [2.2, 0.96]],
		roof = [Vector3(0.71, 0.255, 1.20), Vector3(0, 1.18, 0.32), 0.52, 0.56, 9.0], posts = [-0.84, 0.05, 0.76], hole = [-0.72, 1.30], doors = [-0.74, 0.28, 1.08, 0.27],
		lamps = [[0.60, 0.66, 0.165, 0.080]], grille = [0.66, 0.36, 0.075, "slats"], tails = [[0.60, 0.69, 0.190, 0.070]], bumper = [0.43, 0.060, "black"],
		paint = Color(0.82, 0.82, 0.80), second = Color(0.86, 0.22, 0.0), over = "ends", wheel = ["steel", Color(0.62, 0.63, 0.66)], crew = [2, 3, 2, 0, 0], extras = ["taxi"], pipes = [-0.45]},
	checker = {half = Vector2(0.96, 2.50), axles = Vector2(-1.52, 1.50), edge = 7.0, sleek = 0.15, roll = 0.365, rhd = false,
		top = [[-2.6, 0.92], [-1.3, 1.02], [-0.7, 1.06], [1.5, 1.06], [2.6, 0.96]], low = [[-2.6, 0.32], [0.0, 0.27], [2.6, 0.34]], wide = [[-2.6, 0.94], [0.0, 1.0], [2.6, 0.93]],
		roof = [Vector3(0.77, 0.285, 1.34), Vector3(0, 1.32, 0.38), 0.44, 0.48, 7.0], posts = [-0.84, 0.00, 0.72], hole = [-0.78, 1.44], doors = [-0.80, 0.34, 1.26, 0.34],
		lamps = [[0.76, 0.76, 0.080], [0.565, 0.76, 0.080]], grille = [0.745, 0.42, 0.115, "slats"], tails = [[0.76, 0.74, 0.060], [0.76, 0.60, 0.050]], bumper = [0.48, 0.065, "chrome"], checks = 0.90,
		paint = Color(0.90, 0.46, 0.0), wheel = ["cap", Color(0.82, 0.83, 0.86)], crew = [2, 3, 2, 0, 0], extras = ["taxi"], pipes = [0.5]},
	cadillac = {half = Vector2(1.00, 2.70), axles = Vector2(-1.60, 1.52), edge = 8.0, sleek = 0.2, roll = 0.365, rhd = false, open = true,
		top = [[-2.8, 0.92], [-1.6, 0.98], [-0.6, 1.00], [1.2, 0.99], [2.8, 0.93]], low = [[-2.8, 0.30], [0.0, 0.22], [2.8, 0.32]], wide = [[-2.8, 0.97], [0.0, 1.0], [2.8, 0.97]],
		hole = [-0.56, 1.44], doors = [-0.58, NONE, 0.70, 0.30],
		lamps = [[0.76, 0.79, 0.100]], grille = [0.66, 0.56, 0.130, "mesh"], tails = [[0.885, 0.93, 0.048]], bumper = [0.46, 0.070, "chrome"], strip = 0.62,
		paint = Color(0.92, 0.25, 0.38), wheel = ["cap", Color(0.88, 0.90, 0.93)], white = true, crew = [2, 2, 0, 0, 3], extras = ["fins", "bullets"], pipes = [-0.75, 0.75]},
	gusheshe = {half = Vector2(0.84, 2.13), axles = Vector2(-1.32, 1.25), edge = 10.0, sleek = 0.1, roll = 0.32, rhd = true,
		top = [[-2.2, 0.79], [-1.9, 0.84], [-0.8, 0.93], [1.2, 0.94], [2.2, 0.92]], low = [[-2.2, 0.19], [0.0, 0.16], [2.2, 0.24]], wide = [[-2.2, 0.95], [0.0, 1.0], [2.2, 0.96]],
		roof = [Vector3(0.695, 0.240, 1.10), Vector3(0, 1.155, 0.30), 0.52, 0.42, 9.0], posts = [-0.84, 0.08, 0.72], hole = [-0.68, 1.22], doors = [-0.70, NONE, 0.56, 0.24],
		lamps = [[0.665, 0.675, 0.072], [0.485, 0.675, 0.072]], grille = [0.675, 0.80, 0.085, "slats"], kidneys = true, tails = [[0.60, 0.70, 0.195, 0.068]], bumper = [0.42, 0.060, "black"],
		paint = Color(0.62, 0.008, 0.012), wheel = ["mesh", Color(0.86, 0.87, 0.90)], crew = [2, 2, 2, 0, 1], extras = ["lip"], pipes = [-0.5, -0.42]},
	pickup = {half = Vector2(0.99, 2.62), axles = Vector2(-1.52, 1.50), edge = 12.0, sleek = 0.0, roll = 0.43, rhd = false,
		top = [[-2.7, 1.12], [-1.2, 1.20], [-0.9, 1.22], [2.7, 1.22]], low = [[-2.7, 0.50], [0.0, 0.46], [2.7, 0.52]], wide = [[-2.7, 0.97], [0.0, 1.0], [2.7, 0.99]],
		roof = [Vector3(0.80, 0.285, 0.76), Vector3(0, 1.49, -0.18), 0.36, 0.10, 10.0], posts = [-0.78, 0.90, 0.80], hole = [-0.72, 0.50], bed = [0.66, 2.50], doors = [-0.78, NONE, 0.48, 0.52],
		lamps = [[0.735, 0.87, 0.125, 0.095]], grille = [0.87, 0.58, 0.130, "slats"], tails = [[0.89, 0.93, 0.055, 0.14]], bumper = [0.60, 0.075, "chrome"],
		paint = Color(0.56, 0.018, 0.012), second = Color(0.82, 0.80, 0.74), over = "low", split = 0.80, above = 1.04, wheel = ["eight", Color(0.80, 0.81, 0.84)], crew = [2, 0, 0, 5, 0], extras = ["longhorns", "roofbar"], pipes = [-0.7, 0.7]},
	daf = {half = Vector2(0.78, 1.95), axles = Vector2(-1.12, 1.12), edge = 9.0, sleek = 0.0, roll = 0.29, rhd = false,
		top = [[-2.0, 0.80], [-1.7, 0.85], [-0.75, 0.93], [1.1, 0.93], [2.0, 0.88]], low = [[-2.0, 0.24], [0.0, 0.19], [2.0, 0.27]], wide = [[-2.0, 0.95], [0.0, 1.0], [2.0, 0.95]],
		roof = [Vector3(0.65, 0.245, 1.08), Vector3(0, 1.155, 0.32), 0.48, 0.56, 9.0], posts = [-0.84, 0.10, 0.68], hole = [-0.66, 1.18], doors = [-0.68, NONE, 0.50, 0.26],
		lamps = [[0.575, 0.645, 0.095]], grille = [0.645, 0.42, 0.070, "slats"], tails = [[0.58, 0.68, 0.150, 0.065]], bumper = [0.42, 0.036, "chrome"],
		paint = Color(0.92, 0.20, 0.0), second = Color(0.02, 0.02, 0.024), over = "roof", wheel = ["cap", Color(0.80, 0.82, 0.85)], crew = [2, 2, 2, 0, 1], extras = ["bike"], pipes = [0.4]},
	nova = {half = Vector2(0.93, 2.38), axles = Vector2(-1.38, 1.42), edge = 8.0, sleek = 0.4, roll = 0.345, rhd = false,
		top = [[-2.5, 0.84], [-2.0, 0.89], [-0.8, 0.97], [0.4, 0.97], [1.4, 1.01], [2.5, 0.94]], low = [[-2.5, 0.25], [0.0, 0.18], [2.5, 0.29]], wide = [[-2.5, 0.95], [-1.4, 0.99], [0.0, 0.96], [1.4, 1.0], [2.5, 0.94]],
		roof = [Vector3(0.72, 0.225, 1.22), Vector3(0, 1.165, 0.44), 0.60, 0.72, 9.0], posts = [-0.82, 0.06, 0.50], hole = [-0.64, 1.36], doors = [-0.68, NONE, 0.66, 0.28],
		lamps = [[0.76, 0.675, 0.092]], grille = [0.67, 0.60, 0.085, "slats"], tails = [[0.68, 0.72, 0.145, 0.050]], bumper = [0.47, 0.045, "chrome"],
		paint = Color(0.0, 0.17, 0.065), second = Color(0.84, 0.84, 0.82), over = "", stripes = 0.34, wheel = ["five", Color(0.72, 0.73, 0.76)], crew = [2, 2, 2, 0, 1], pipes = [-0.5, 0.5]},
	trabant = {half = Vector2(0.78, 1.80), axles = Vector2(-1.00, 1.06), edge = 8.5, sleek = 0.0, roll = 0.285, rhd = false,
		top = [[-1.9, 0.86], [-1.5, 0.90], [-0.7, 0.95], [1.1, 0.95], [1.9, 0.93]], low = [[-1.9, 0.26], [0.0, 0.21], [1.9, 0.28]], wide = [[-1.9, 0.95], [0.0, 1.0], [1.9, 0.94]],
		roof = [Vector3(0.64, 0.26, 1.02), Vector3(0, 1.19, 0.26), 0.44, 0.36, 8.0], posts = [-0.84, 0.10, 0.80], hole = [-0.64, 1.08], doors = [-0.66, NONE, 0.46, 0.28],
		lamps = [[0.595, 0.695, 0.110]], grille = [0.68, 0.38, 0.100, "slats"], tails = [[0.665, 0.74, 0.055, 0.105]], bumper = [0.42, 0.038, "chrome"], strip = 0.70,
		paint = Color(0.27, 0.50, 0.60), second = Color(0.84, 0.84, 0.80), over = "roof", wheel = ["cap", Color(0.80, 0.82, 0.85)], crew = [2, 2, 2, 0, 1], pipes = [0.45]},
	sahin = {half = Vector2(0.84, 2.12), axles = Vector2(-1.25, 1.24), edge = 12.0, sleek = 0.0, roll = 0.305, rhd = false,
		top = [[-2.2, 0.77], [-1.9, 0.81], [-0.85, 0.90], [1.3, 0.92], [2.2, 0.89]], low = [[-2.2, 0.17], [0.0, 0.13], [2.2, 0.20]], wide = [[-2.2, 0.97], [0.0, 1.0], [2.2, 0.97]],
		roof = [Vector3(0.705, 0.255, 1.16), Vector3(0, 1.145, 0.28), 0.50, 0.42, 10.0], posts = [-0.84, 0.06, 0.80], hole = [-0.72, 1.26], doors = [-0.74, 0.28, 1.10, 0.20],
		lamps = [[0.61, 0.63, 0.150, 0.075]], grille = [0.63, 0.42, 0.072, "slats"], tails = [[0.60, 0.67, 0.190, 0.075]], bumper = [0.37, 0.065, "black"],
		paint = Color(0.84, 0.85, 0.86), wheel = ["mesh", Color(0.90, 0.91, 0.94)], crew = [2, 3, 2, 0, 0], extras = ["bead", "lip"], pipes = [-0.45, -0.36]},
	cinquecento = {half = Vector2(0.74, 1.60), axles = Vector2(-0.98, 0.98), edge = 4.6, sleek = 0.0, roll = 0.275, rhd = false,
		top = [[-1.7, 0.74], [-1.2, 0.87], [-0.6, 0.93], [0.6, 0.93], [1.1, 0.89], [1.7, 0.74]], low = [[-1.7, 0.26], [0.0, 0.20], [1.7, 0.28]], wide = [[-1.7, 0.88], [0.0, 1.0], [1.7, 0.90]],
		roof = [Vector3(0.60, 0.27, 0.98), Vector3(0, 1.15, 0.16), 0.38, 0.44, 6.0], posts = [-0.82, 0.12, 0.72], hole = [-0.58, 0.98], doors = [-0.60, NONE, 0.38, 0.26], sunroof = [0.02, 0.62, 0.62],
		lamps = [[0.49, 0.665, 0.095]], tails = [[0.52, 0.60, 0.045, 0.080]], bumper = [0.38, 0.030, "chrome"],
		paint = Color(0.35, 0.70, 0.66), wheel = ["cap", Color(0.80, 0.82, 0.85)], crew = [2, 0, 2, 3, 0], extras = ["whiskers"], pipes = [-0.3]},
	ute = {half = Vector2(0.93, 2.45), axles = Vector2(-1.46, 1.42), edge = 9.0, sleek = 0.2, roll = 0.34, rhd = true,
		top = [[-2.5, 0.84], [-2.0, 0.89], [-0.9, 0.96], [0.4, 0.98], [1.4, 1.00], [2.5, 0.97]], low = [[-2.5, 0.22], [0.0, 0.17], [2.5, 0.26]], wide = [[-2.5, 0.95], [0.0, 1.0], [2.5, 0.96]],
		roof = [Vector3(0.73, 0.230, 0.78), Vector3(0, 1.175, -0.06), 0.52, 0.16, 9.0], posts = [-0.78, 0.90, 0.74], hole = [-0.66, 0.60], bed = [0.82, 2.32], doors = [-0.74, NONE, 0.56, 0.26],
		lamps = [[0.755, 0.665, 0.088], [0.565, 0.665, 0.075]], grille = [0.665, 0.46, 0.085, "slats"], tails = [[0.83, 0.74, 0.045, 0.12]], bumper = [0.46, 0.045, "chrome"],
		paint = Color(0.92, 0.50, 0.0), second = Color(0.014, 0.014, 0.016), over = "", stripes = 0.40, wheel = ["five", Color(0.80, 0.81, 0.84)], crew = [2, 0, 0, 5, 0], pipes = [-0.6, 0.6]},
}

const SOLID := """shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;
"""
const CLEAR := """shader_type spatial;
render_mode cull_disabled, depth_draw_never, blend_mix;
"""
const LOOK := """
uniform vec4 axles;            // Where the arches are along the car, how wide they are and how high.
uniform vec4 hole;             // The cabin: its middle, half its width and length, and above what height it is cut out.
uniform vec4 bed;
uniform vec4 doors;            // Front gap, middle gap, back gap, and how low they reach.
uniform vec4 lids;             // Where the hood ends and the trunk begins, and half how wide they are there.
uniform vec4 split;            // The other paint: below this height, above that one, on the doors (1) or beside them (-1), on the roof.
uniform vec4 marks;            // A chrome strip, a band of checks, half the width of the stripes, and the flag on the roof.
uniform vec4 posts;            // Of the side windows, and half the width of the post.
uniform vec4 lid;              // Half the size of the roof.
uniform vec4 sunroof;          // Its middle and half its width and length, from -1 to 1.
uniform vec3 coat : source_color = vec3(.5, .02, .4);
uniform vec3 flip : source_color = vec3(.1, .1, .8);
uniform vec3 second : source_color = vec3(.8);
uniform vec3 inside : source_color = vec3(.2);
uniform float candy = 0.;
uniform float shine = 1.;      // How bright its lamps are.
uniform float brake = 0.;
uniform float day = 0.;
varying vec3 p;
varying vec3 away;
varying vec3 q;                // On the roof: where this is between its ends, from -1 to 1.
varying flat float made;
varying flat float more;
varying flat vec3 own;
float h1(vec2 a) { a = fract(a * vec2(123.34, 456.21)); a += dot(a, a + 45.32); return fract(a.x * a.y); }
float box(vec2 a, vec2 half_, float r) { vec2 d = abs(a) - half_ + r; return length(max(d, 0.)) + min(max(d.x, d.y), 0.) - r; }
float ink(float d, float w) { float f = fwidth(d) * .8 + .0001; return smoothstep(w + f, w - f, abs(d)) * clamp(w / f * 1.4, .25, 1.); }
float fill(float d) { float f = fwidth(d) * .7 + .0001; return smoothstep(f, -f, d); }
void vertex() {
	p = VERTEX;
	away = NORMAL;
	q = COLOR.rgb * 2. - 1.;
	made = floor(UV2.x + .5);
	more = UV2.y;
	own = COLOR.rgb;
}
// How far inside a window this point of the roof is, in metres. Outside of them it is below 0.
float pane(vec3 at) {
	vec3 a = abs(at);
	float h = at.y * .5 + .5;
	if (a.y > max(a.x, a.z)) return -1.;
	if (a.x > a.z) {
		float z_ = min(min(at.z - posts.x, posts.z - at.z), posts.y < .85 ? abs(at.z - posts.y) - posts.w : 9.);
		return min(z_ * lid.z, min(h - .10, .84 - h) * 2. * lid.y);
	}
	return min(((at.z < 0. ? .90 : .84) - a.x) * lid.x, min(h - .10, .87 - h) * 2. * lid.y);
}
bool lifted(vec3 at) { return sunroof.z > 0. && at.y > .6 && abs(at.x) < sunroof.y && abs(at.z - sunroof.x) < sunroof.z; }
"""

const PAINTED := """
	vec2 side = vec2(p.z, p.y);
	if (abs(p.x) > .45 && min(length(side - vec2(axles.x, axles.w)), length(side - vec2(axles.y, axles.w))) < axles.z) discard;
	if (hole.z > 0. && p.y > hole.w && box(vec2(p.x, p.z - hole.x), hole.yz, .06) < 0.) discard;
	if (bed.z > 0. && p.y > bed.w && box(vec2(p.x, p.z - bed.x), bed.yz, .05) < 0.) discard;
	vec3 n = normalize(away);
	float facing = clamp(dot(NORMAL, VIEW), 0., 1.);
	float up = smoothstep(.45, .7, n.y);
	float flank = smoothstep(.5, .75, abs(n.x));
	float x = abs(p.x);
	float on_door = smoothstep(.004, -.004, max(doors.x - p.z, p.z - doors.z));
	float other = max(fill(p.y - split.x), fill(split.y - p.y));
	other = max(other, split.z > .5 ? flank * on_door : split.z < -.5 ? flank * (1. - on_door) : 0.);
	float stripe = up * fill(abs(x - marks.z * .62) - marks.z * .28) * step(.01, marks.z);
	other = max(other, stripe);
	vec3 c = mix(coat, second, other);
	c = mix(mix(c, flip, candy * (1. - other)), c, smoothstep(.1, .85, facing));
	float flake = h1(floor(p.xz * 420.) + floor(p.y * 420.));
	c *= mix(1., .82 + .5 * flake * flake, .35 + .65 * candy);
	METALLIC = mix(.22, .62, candy); ROUGHNESS = .27; CLEARCOAT = 1.; CLEARCOAT_ROUGHNESS = .03;
	float reach = step(doors.w, p.y);
	float line = flank * reach * max(max(ink(p.z - doors.x, .0045), ink(p.z - doors.z, .0045)), ink(p.z - doors.y, .0045));
	line = max(line, flank * on_door * ink(p.y - doors.w, .0045));
	line = max(line, up * ink(x - lids.y, .0045) * max(step(p.z, lids.x), 0.));
	line = max(line, up * ink(p.z - lids.x, .0045) * step(x, lids.y));
	line = max(line, up * max(ink(p.z - lids.z, .0045) * step(x, lids.w), ink(x - lids.w, .0045) * step(lids.z, p.z)));
	float strip = flank * ink(p.y - marks.x, .011);
	float grip = doors.y < 9. ? min(abs(p.z - doors.y + .13), abs(p.z - doors.z + .13)) : abs(p.z - doors.z + .15);
	strip = max(strip, flank * fill(box(vec2(grip, p.y - split.w), vec2(.062, .012), .008)));
	if (marks.y > 0.) {
		float band = flank * fill(abs(p.y - marks.y) - .052);
		float odd = mod(floor((p.y - marks.y) / .052) + floor(p.z / .052), 2.);
		c = mix(c, vec3(odd > .5 ? .012 : .80), band);
	}
	// Pressed edges: the light turns sharply over them.
	float fold = p.y - split.w + .05;
	vec3 pressed = normalize(n + vec3(0., sign(fold) * exp(-abs(fold) * 30.) * .26 * flank, 0.));
	NORMAL = normalize((VIEW_MATRIX * MODEL_MATRIX * vec4(pressed, 0.)).xyz) * (FRONT_FACING ? 1. : -1.);
	c = mix(c, vec3(.86), strip);
	METALLIC = mix(METALLIC, 1., strip); ROUGHNESS = mix(ROUGHNESS, .1, strip);
	c = mix(c, vec3(.008), line * .95);
	METALLIC *= 1. - line; CLEARCOAT *= 1. - .7 * line;
	ALBEDO = c;
	if (!FRONT_FACING) {            // The inside of the doors.
		float ribs = .8 + .2 * smoothstep(.2, .3, abs(fract(p.z * 9.) - .5));
		ALBEDO = inside * ribs * smoothstep(.15, .5, p.y); METALLIC = 0.; ROUGHNESS = .6; CLEARCOAT = 0.;
		EMISSION = ALBEDO * tone * .22 * (1. - day);
	}
"""

const ROOFED := """
	if (lifted(q) || q.y < -.985) discard;      // Nor has it a floor.
	float glass = pane(q);
	if (glass > 0.) discard;
	float facing = clamp(dot(NORMAL, VIEW), 0., 1.);
	float seal = step(-.022, glass);
	float top_ = smoothstep(.55, .85, q.y);
	vec3 c = mix(coat, second, step(.5, lid.w));
	if (marks.w > .5 && top_ > .5) {          // The Union Jack.
		vec2 f = vec2(q.z * 1.55, q.x);
		float cross_ = min(abs(f.x), abs(f.y));
		float slant = min(abs(f.x - f.y * 1.55), abs(f.x + f.y * 1.55)) * .84;
		c = vec3(.012, .03, .22);
		c = mix(c, vec3(.82), fill(slant - .19)); c = mix(c, vec3(.60, .01, .03), fill(slant - .07));
		c = mix(c, vec3(.82), fill(cross_ - .30)); c = mix(c, vec3(.60, .01, .03), fill(cross_ - .18));
	}
	c = mix(mix(c, flip, candy), c, smoothstep(.1, .85, facing));
	ALBEDO = mix(c, vec3(.80), seal); METALLIC = mix(mix(.22, .62, candy), 1., seal); ROUGHNESS = mix(.27, .12, seal); CLEARCOAT = 1. - seal; CLEARCOAT_ROUGHNESS = .03;
	if (!FRONT_FACING) {
		float dots = smoothstep(.30, .12, length(fract(p.xz * 28.) - .5));
		ALBEDO = vec3(.30, .27, .23) * (1. - .35 * dots); METALLIC = 0.; ROUGHNESS = .95; CLEARCOAT = 0.;
		EMISSION = ALBEDO * tone * .16 * (1. - day);
	}
"""

const REST := """
void fragment() {
	int kind = int(made);
	int w = window_of(CAMERA_POSITION_WORLD);
	vec3 tone = tones[w].rgb * (.55 + .45 * tones[w].w);
	if (kind == 0) { %s }
	else if (kind == 11) { %s }
	else if (kind == 12) { ALBEDO = vec3(.003); ROUGHNESS = 1.; SPECULAR = .0; }
	else if (kind == 1) { ALBEDO = vec3(.018); ROUGHNESS = .45; }
	else if (kind == 2) { ALBEDO = vec3(.93, .94, .96); METALLIC = 1.; ROUGHNESS = .08; }
	else if (kind == 3) {
		vec2 f = vec2(0.);
		vec3 c = own;
		if (more > 1.5) {            // A rug: a border, and diamonds within it.
			vec2 a = vec2(p.x, p.z * 1. + p.y) * 7.;
			float d = abs(fract(a.x) - .5) + abs(fract(a.y) - .5);
			c = mix(vec3(.30, .012, .020), vec3(.50, .34, .14), smoothstep(.06, .03, abs(d - .36)));
			c = mix(c, vec3(.02, .05, .16), smoothstep(.20, .17, d));
			c = mix(c, vec3(.60, .50, .32), smoothstep(.08, .05, d));
		} else if (more > .5) {     // Cloth with ribs.
			f.x = abs(fract(p.x * 17.) - .5);
			c *= .72 + .28 * smoothstep(.08, .2, f.x);
		}
		ALBEDO = c; ROUGHNESS = .8; SPECULAR = .3;
		EMISSION = c * (.03 + tone * .30) * (1. - .8 * day);
	}
	else if (kind == 4) { ALBEDO = vec3(.022); ROUGHNESS = .78; }
	else if (kind == 5) { ALBEDO = own; METALLIC = 1.; ROUGHNESS = .16; }
	else if (kind == 6) { ALBEDO = vec3(.03, .03, .036); ROUGHNESS = .9; }
	else if (kind == 7) { ALBEDO = vec3(.1); EMISSION = own * 3. * shine * more; }
	else if (kind == 8) { ALBEDO = vec3(.2, .0, .0); EMISSION = vec3(1., .03, .02) * (.8 + 3. * brake); }
	else if (kind == 9) { ALBEDO = vec3(.30); METALLIC = .9; ROUGHNESS = .35; }
	else { ALBEDO = own; ROUGHNESS = .35; EMISSION = own * (.05 + tone * .10) * (1. - day); }
	if (kind != 0 && kind != 11 && !FRONT_FACING) discard;
}
"""

const GLASS := """
uniform float tint = .05;
void fragment() {
	if (lifted(q) || q.y < -.985) discard;      // Nor has it a floor.
	float glass = pane(q);
	vec3 a = abs(q);
	if (glass < 0. || (a.x > a.z && a.x > a.y)) discard;      // The side windows are down: somebody sits in them.
	float edge = pow(1. - abs(dot(normalize(NORMAL), VIEW)), 3.);
	float band = q.z < 0. ? smoothstep(.55, .80, q.y) : 0.;
	ALBEDO = vec3(.01, .015, .02); ROUGHNESS = .02; METALLIC = 0.; SPECULAR = 1.;
	ALPHA = clamp(tint + .45 * edge + .35 * band, 0., .9);
}
"""

static var _shaders := {}
static var _made := {}
static var _jobs := {}      ## Cars that are being shaped: [the task, what it makes].

static func _shader(glass: bool) -> Shader:
	if not _shaders.has(glass):
		var it := Shader.new()
		it.code = CLEAR + LOOK + GLASS if glass else SOLID + LOOK + Kitten.WINDOWS + REST % [PAINTED, ROOFED]
		_shaders[glass] = it
	return _shaders[glass]

## The height of the sill, where a cabin begins.
static func belt(what: Dictionary) -> float:
	return Car._run(what.top, (what.hole[0] + what.hole[1]) / 2)

static func look(kind: String, livery := {}, glass := false) -> ShaderMaterial:
	var what: Dictionary = KINDS[kind]
	var it := ShaderMaterial.new()
	it.shader = _shader(glass)
	var roll: float = what.roll
	var tell := func(key: String, value: Variant) -> void: it.set_shader_parameter(key, value)
	var sill := belt(what)
	tell.call("axles", Vector4(what.axles.x, 99.0 if what.get("skirts", false) else what.axles.y, roll + 0.055, roll + 0.005))
	var wide: float = what.roof[0].x * 0.99 if what.has("roof") else what.half.x - 0.24
	tell.call("hole", Vector4((what.hole[0] + what.hole[1]) / 2, wide, (what.hole[1] - what.hole[0]) / 2, sill - 0.10))
	if what.has("bed"):
		tell.call("bed", Vector4((what.bed[0] + what.bed[1]) / 2, what.half.x - 0.13, (what.bed[1] - what.bed[0]) / 2, sill - 0.14))
	tell.call("doors", Vector4(what.doors[0], what.doors[1], what.doors[2], what.doors[3]))
	var back: float = NONE if what.has("bed") else what.hole[1] + 0.20
	tell.call("lids", Vector4(what.hole[0] - 0.12, what.half.x * 0.80, back, what.half.x * 0.78))
	var over: String = what.get("over", "")
	tell.call("split", Vector4(what.get("split", -9.0) if over == "low" else -9.0, what.get("above", NONE), 1.0 if over == "doors" else -1.0 if over == "ends" else 0.0, sill - 0.13))
	tell.call("marks", Vector4(what.get("strip", -9.0), what.get("checks", 0.0), what.get("stripes", 0.0), 1.0 if "jack" in what.get("extras", []) else 0.0))
	if what.has("roof"):
		tell.call("posts", Vector4(what.posts[0], what.posts[1], what.posts[2], 0.055))
		tell.call("lid", Vector4(what.roof[0].x, what.roof[0].y, what.roof[0].z, 1.0 if over in ["roof", "doors"] else 0.0))
	if what.has("sunroof"):
		tell.call("sunroof", Vector4(what.sunroof[0], what.sunroof[1], what.sunroof[2], 0))
	var paint: Color = Color.html(livery.paint).srgb_to_linear() if livery.has("paint") else what.paint
	# These numbers are as light adds up, and the shader wants them as a screen shows them.
	tell.call("coat", paint.linear_to_srgb())
	tell.call("flip", (what.get("flip", paint.darkened(0.4)) as Color).linear_to_srgb())
	tell.call("second", Color.html(livery.second) if livery.has("second") else (what.get("second", paint) as Color).linear_to_srgb())
	tell.call("inside", Color(0.42, 0.36, 0.30) if not what.get("open", false) else Color(0.80, 0.76, 0.70))
	tell.call("candy", what.get("candy", 0.0))
	return it

# What it is made of

## The body with everything on it that does not turn, and the glass of its cabin (null without a roof).
static func make(kind: String) -> Array:
	if not _made.has(kind):
		var shape: Array = []
		if _jobs.has(kind):
			WorkerThreadPool.wait_for_task_completion(_jobs[kind][0])
			shape = _jobs[kind][1]
			_jobs.erase(kind)
		else:
			shape = _shape(kind)
		_made[kind] = [shape[0].mesh(), shape[1].mesh() if shape[1] else null]
	return _made[kind]

## Shapes a car on another core, as that takes longer than a frame. True once `make` has nothing to wait for.
static func ahead(kind: String) -> bool:
	if _made.has(kind):
		return true
	if not _jobs.has(kind):
		var out := []
		_jobs[kind] = [WorkerThreadPool.add_task(func() -> void: out.append_array(_shape(kind))), out]
	return WorkerThreadPool.is_task_completed(_jobs[kind][0])

static func _shape(kind: String) -> Array:
	var what: Dictionary = KINDS[kind]
	var s := Solids.new()
	Car._shell(s, what, 18, 14, 56)
	Car._arches(s, what)
	_under(s, what)
	_cabin(s, what)
	_front(s, what)
	_back(s, what)
	for it in what.get("extras", []):
		_extra(s, what, it)
	var panes: Solids = null
	if what.has("roof"):
		_roof(s, what)
		panes = Solids.new()
		_roof(panes, what)
	elif what.get("open", false):
		s.made_of = Car.CHROME
		s.pipe(screen(what) * Car.screen_edge(), 0.020, 8)
	return [s, panes]

## An open car's windscreen is the convertible's, a little wider and where its hood ends.
static func screen(what: Dictionary) -> Transform3D:
	return Transform3D(Basis.from_scale(Vector3(what.half.x / 0.965, 1, 1)), Vector3(0, Car._run(what.top, what.hole[0]) - 0.925, what.hole[0] + 0.05 + 0.56 - 0.05))

static func _under(s: Solids, what: Dictionary) -> void:
	s.made_of = Car.DARK
	var w: float = what.half.x * 0.76
	var low: float = Car._run(what.low, 0.0)
	s.block(Vector3(0, low + 0.10, 0), Vector3(w, 0.08, what.half.y - 0.25), 8, Basis.IDENTITY, 4)
	for z in [what.axles.x, what.axles.y]:
		s.block(Vector3(0, low + 0.26, z), Vector3(w * 0.80, 0.22, what.roll + 0.16), 8, Basis.IDENTITY, 3)

## The cabin: see `hole` and `roof`. Each point keeps where it is between the ends of the roof, for the windows.
static func _roof(s: Solids, what: Dictionary) -> void:
	s.made_of = Car.SKIN
	s.also = 0
	var half: Vector3 = what.roof[0]
	var mid: Vector3 = what.roof[1]
	var e: float = what.roof[4]
	_bent(s, func(q: Vector3) -> Vector3:
		var h := (q.y + 1) / 2
		var z: float = q.z * half.z + h * (what.roof[2] if q.z < 0 else -what.roof[3]) * absf(q.z)
		return mid + Vector3(q.x * half.x * (1.10 - 0.20 * h), q.y * half.y + 0.03 * h * (1 - q.x * q.x), z), e, Vector3i(14, 12, 22))

## A rounded block, bent by `bend`, that stands square on its foot. The rounder, the smaller `e`.
static func _bent(s: Solids, bend: Callable, e: float, cuts: Vector3i) -> void:
	var on := func(c: Vector3) -> Vector3:
		var a := c.abs()
		if c.y < 0:
			return c / maxf(1.0, pow(pow(a.x, e) + pow(a.z, e), 1.0 / e))
		return c / pow(pow(a.x, e) + pow(a.y, e) + pow(a.z, e), 1.0 / e)
	s.cube(func(c: Vector3) -> Array:
		var u := Vector3(0, 0, 0.02) if absf(c.y) == 1.0 else Vector3(0, 0.02, 0) if absf(c.x) == 1.0 else Vector3(0.02, 0, 0)
		var v := Vector3(0.02, 0, 0) * signf(c.y) if absf(c.y) == 1.0 else Vector3(0, 0, 0.02) * signf(c.x) if absf(c.x) == 1.0 else Vector3(0, 0.02, 0) * signf(c.z)
		var q: Vector3 = on.call(c)
		s.paint = Color(q.x, q.y, q.z) * 0.5 + Color(0.5, 0.5, 0.5)
		var near := func(d: Vector3) -> Vector3: return bend.call(on.call(c + d))
		return [bend.call(q), (near.call(u) - near.call(-u) as Vector3).cross(near.call(v) - near.call(-v)).normalized()], cuts.x, cuts.y, cuts.z)

static func _along(list: Array, t: float) -> float:
	var k := clampf(t, 0.0, 1.0) * (list.size() - 1)
	return lerpf(list[floori(k)], list[ceili(k)], k - floorf(k))

## How high the body is at (x, z).
static func deck(what: Dictionary, x: float, z: float) -> float:
	var c := Vector3(x / what.half.x, 1, z / what.half.y)
	for k in 9:
		var got := Car._bend(what, c)
		c.x = clampf(c.x + (x - got.x) / what.half.x, -1, 1)
		c.z = clampf(c.z + (z - got.z) / what.half.y, -1, 1)
	return Car._bend(what, c).y

## Where everybody sits, how big they are, and where the wheel is.
static func places(what: Dictionary) -> Dictionary:
	var open: bool = what.get("open", false)
	var sill := belt(what)
	var top: float = what.roof[1].y + what.roof[0].y if what.has("roof") else NONE
	var it := {sill = sill, top = top, size = 0.94 if open else clampf((top - sill + 0.40) / 1.08, 0.62, 0.90), low = sill - (0.33 if open else 0.43)}
	it.front = what.hole[0] + (0.77 if open else 0.74)
	it.rear = minf(it.front + 0.76, what.hole[1] - 0.24)
	it.x = what.half.x * 0.40
	it.driver = Vector3(it.x if what.rhd else -it.x, it.low, it.front)
	it.helm = it.driver + Vector3(0, 0.32, -0.41) * it.size
	return it

static func _cabin(s: Solids, what: Dictionary) -> void:
	var at := places(what)
	var open: bool = what.get("open", false)
	var w: float = what.roof[0].x if what.has("roof") else what.half.x - 0.24
	var mid: float = (what.hole[0] + what.hole[1]) / 2
	var long: float = (what.hole[1] - what.hole[0]) / 2
	var rug: bool = "rug" in what.get("extras", [])
	var hide := Color(0.90, 0.84, 0.74) if open else Color(0.17, 0.13, 0.11)
	s.made_of = Car.LEATHER
	s.also = 0.0
	s.paint = Color(0.05, 0.045, 0.05)
	s.block(Vector3(0, at.low - 0.20, mid), Vector3(w, 0.03, long + 0.05), 8, Basis.IDENTITY, 3)
	s.block(Vector3(0, at.sill - 0.28, what.hole[1] + 0.02), Vector3(w, 0.26, 0.05), 8, Basis.IDENTITY, 3)
	# Dash: a shelf, a lit cluster before the driver, a radio, and the column.
	var z: float = what.hole[0] + 0.14
	s.paint = Color(0.075, 0.065, 0.065)
	s.block(Vector3(0, at.sill - 0.105, z), Vector3(w + 0.02, 0.105, 0.17), 6, Basis(Vector3.RIGHT, 0.10), 6)
	s.block(Vector3(at.driver.x, at.sill + 0.005, z + 0.07), Vector3(0.20, 0.055, 0.085), 5, Basis.IDENTITY, 5)
	s.made_of = Car.WHITE_LAMP
	for k in 2:
		s.also = 0.42
		s.paint = Color(0.25, 0.75, 0.45)
		_coin(s, Vector3(at.driver.x + (k - 0.5) * 0.17, at.sill - 0.012, z + 0.158), 0.058, 1)
		s.also = 0.55
		s.paint = Color(1.0, 0.22, 0.05)
		s.block(Vector3(at.driver.x + (k - 0.5) * 0.17 + 0.014, at.sill + 0.004, z + 0.162), Vector3(0.004, 0.032, 0.003), 8, Basis(Vector3.BACK, -0.6 + k * 0.9), 2)
	s.also = 0.30
	s.paint = Color(0.95, 0.55, 0.15)
	s.block(Vector3(0, at.sill - 0.10, z + 0.166), Vector3(0.10, 0.018, 0.006), 8, Basis.IDENTITY, 2)
	s.also = 0.0
	s.made_of = Car.TRIM
	s.pipe(PackedVector3Array([at.helm, Vector3(at.helm.x, at.sill - 0.12, z + 0.05)]), 0.028, 8)
	# The gear stick.
	s.made_of = Car.CHROME
	var knob := Vector3(0, at.low + 0.26, at.front - 0.22)
	s.pipe(PackedVector3Array([Vector3(0, at.low - 0.15, at.front - 0.34), knob]), 0.010, 6)
	s.made_of = Car.CALIPER
	s.paint = Color(0.95, 0.30, 0.42) if "rose" in what.get("extras", []) else Color(0.03, 0.03, 0.03)
	s.block(knob + Vector3(0, 0.02, 0), Vector3(0.030, 0.034, 0.030), 2.2, Basis.IDENTITY, 6)
	# Seats: two in front, and a bench.
	s.made_of = Car.LEATHER
	var seats := [[at.driver.x, at.front, 0.23 * what.half.x / 0.9], [-at.driver.x, at.front, 0.23 * what.half.x / 0.9]]
	if what.crew[1]:
		seats.append([0.0, at.rear, w - 0.07])
	for seat in seats:
		s.also = 2.0 if rug and seat[0] == 0.0 else 1.0
		s.paint = hide
		s.block(Vector3(seat[0], at.low - 0.07, seat[1]), Vector3(seat[2], 0.075, 0.24), 5, Basis(Vector3.RIGHT, 0.08), 6)
		s.block(Vector3(seat[0], at.low + 0.17, seat[1] + 0.245), Vector3(seat[2], 0.25, 0.055), 5, Basis(Vector3.RIGHT, 0.16), 6)
	s.also = 0.0
	# The mirror, and under a roof what hangs from it is a part of its own (`charm`).
	s.made_of = Car.TRIM
	if not open:
		s.block(hook(what) + Vector3(0, 0.02, 0), Vector3(0.11, 0.030, 0.012), 4, Basis.IDENTITY, 4)
		s.block(Vector3(0, at.sill - 0.02, what.hole[1] + 0.04), Vector3(w * 0.96, 0.015, 0.10), 6, Basis.IDENTITY, 3)
	if what.has("bed"):
		var floor_ := bed_floor(what)
		s.made_of = Car.TRIM
		s.block(Vector3(0, floor_ - 0.02, (what.bed[0] + what.bed[1]) / 2), Vector3(what.half.x - 0.10, 0.02, (what.bed[1] - what.bed[0]) / 2 + 0.03), 9, Basis.IDENTITY, 3)
		for x in [-0.45, -0.15, 0.15, 0.45]:
			s.block(Vector3(x, floor_ + 0.004, (what.bed[0] + what.bed[1]) / 2), Vector3(0.05, 0.012, (what.bed[1] - what.bed[0]) / 2), 9, Basis.IDENTITY, 2)

static func bed_floor(what: Dictionary) -> float:
	return belt(what) - 0.46

## Where the mirror hangs from the roof.
static func hook(what: Dictionary) -> Vector3:
	var half: Vector3 = what.roof[0]
	return Vector3(0, what.roof[1].y + half.y - 0.115, what.roof[1].z - half.z + what.roof[2] * 0.82 + 0.10)

## A round plate that faces along z: 1 is back, -1 is ahead.
static func _coin(s: Solids, at: Vector3, r: float, way: float, thick := 0.008) -> void:
	_turned(s, at, way, PackedVector2Array([Vector2(thick, 0), Vector2(thick * 0.8, r * 0.7), Vector2(0, r)]), 20)

static func _turned(s: Solids, at: Vector3, way: float, shape: PackedVector2Array, sides := 24) -> void:
	var it := Solids.new()
	it.made_of = s.made_of
	it.also = s.also
	it.paint = s.paint
	it.turned(shape, sides)
	s.add(it, Transform3D(Basis(Vector3.UP, -way * PI / 2), at))

## Where the nose (-1) or the tail (1) is, this far to the side and this high.
static func face(what: Dictionary, x: float, y: float, way: float) -> Vector3:
	var c := Vector3(x / what.half.x, 0, way)
	for k in 9:
		var got := Car._bend(what, c)
		c.x = clampf(c.x + (x - got.x) / what.half.x, -1, 1)
		c.y = clampf(c.y + (y - got.y) * 1.8, -1, 1)
	return Car._bend(what, c)

static func _lamp(s: Solids, what: Dictionary, it: Array, way: float) -> void:
	for side in [-1.0, 1.0]:
		var at := face(what, it[0] * side, it[1], way)
		at.z += way * 0.012
		if it.size() == 3:       # Sunk into a nose that leans back.
			at.z -= way * 0.18 * absf(face(what, at.x, at.y + it[2], way).z - face(what, at.x, at.y - it[2], way).z)
		if it.size() == 3:
			var r: float = it[2]
			s.made_of = Car.CHROME
			s.also = 0.0
			_turned(s, at, way, PackedVector2Array([Vector2(0.004, r * 0.96), Vector2(0.030, r), Vector2(0.034, r + 0.010), Vector2(0.022, r + 0.020), Vector2(-0.10, r + 0.022)]))
			s.made_of = Car.WHITE_LAMP if way < 0 else Car.RED_LAMP
			s.also = 1.0
			s.paint = Color(1.0, 0.90, 0.72)
			_turned(s, at, way, PackedVector2Array([Vector2(0.026, 0), Vector2(0.020, r * 0.62), Vector2(0.002, r * 0.98)]))
		else:
			var half := Vector3(it[2], it[3], 0.030)
			s.made_of = Car.CHROME if what.bumper[2] == "chrome" else Car.TRIM
			s.also = 0.0
			s.block(at - Vector3(0, 0, way * 0.012), half + Vector3(0.014, 0.014, 0.012), 9, Basis.IDENTITY, 3)
			s.made_of = Car.WHITE_LAMP if way < 0 else Car.RED_LAMP
			s.also = 1.0
			s.paint = Color(1.0, 0.90, 0.72)
			s.block(at + Vector3(0, 0, way * 0.006), half, 9, Basis.IDENTITY, 3)
	s.also = 0.0

static func _bumper(s: Solids, what: Dictionary, way: float) -> void:
	var it: Array = what.bumper
	s.made_of = Car.CHROME if it[2] == "chrome" else Car.TRIM
	var w: float = what.half.x * 0.93
	for row in [-0.5, 0.5]:
		var path := PackedVector3Array()
		var y: float = it[0] + row * it[1]
		for side in [-1.0, 1.0]:
			for k in 3:
				var z: float = way * (what.half.y - 0.42 + 0.14 * (k if side < 0 else 2 - k))
				if k < 2 and side < 0 or k > 0 and side > 0:
					path.append(Vector3(side * (Car.flank(what, y, z) + 0.035), y, z))
			if side < 0:
				for k in 9:
					var x := lerpf(-w, w, k / 8.0)
					path.append(face(what, x, y, way) + Vector3(0, 0, way * 0.060))
		s.pipe(path, it[1] * 0.62, 8)

static func _front(s: Solids, what: Dictionary) -> void:
	if what.has("grille"):
		var y: float = what.grille[0]
		var w: float = what.grille[1]
		var h: float = what.grille[2]
		var style: String = what.grille[3]
		s.made_of = Car.DARK
		for k in 7:
			for row in [-0.75, -0.25, 0.25, 0.75]:
				var at := face(what, lerpf(-w, w, (k + 0.5) / 7.0), y + h * row, -1)
				s.block(at + Vector3(0, 0, -0.004), Vector3(w / 7.0 + 0.012, h / 4 + 0.002, 0.014), 10, Basis.IDENTITY, 2)
		s.made_of = Car.CHROME
		var rim := PackedVector3Array()
		for k in 7:
			rim.append(face(what, lerpf(-w, w, k / 6.0), y + h, -1) + Vector3(0, 0, -0.022))
		for k in 7:
			rim.append(face(what, lerpf(w, -w, k / 6.0), y - h, -1) + Vector3(0, 0, -0.022))
		s.pipe(rim, 0.011, 6, true)
		if style == "bars":
			var n := int(w / 0.019)
			for k in n:
				var x := lerpf(-w, w, (k + 0.5) / n)
				s.block(face(what, x, y, -1) + Vector3(0, 0, -0.022), Vector3(0.0055, h, 0.008), 8, Basis.IDENTITY, 2)
		else:
			if style == "mesh":
				var n := int(w / 0.045)
				for k in n:
					var x := lerpf(-w, w, (k + 0.5) / n)
					s.pipe(PackedVector3Array([face(what, x, y - h, -1) + Vector3(0, 0, -0.019), face(what, x, y, -1) + Vector3(0, 0, -0.019), face(what, x, y + h, -1) + Vector3(0, 0, -0.019)]), 0.0035, 4)
			for k in 4:
				var path := PackedVector3Array()
				for n in 7:
					path.append(face(what, lerpf(-w, w, n / 6.0), y + h * (k - 1.5) / 2.0, -1) + Vector3(0, 0, -0.020))
				s.pipe(path, 0.0065, 5)
		if what.get("kidneys", false):
			for side in [-1.0, 1.0]:
				s.block(face(what, side * 0.060, y, -1) + Vector3(0, 0, -0.026), Vector3(0.050, h * 0.96, 0.016), 5, Basis.IDENTITY, 4)
				s.made_of = Car.DARK
				s.block(face(what, side * 0.060, y, -1) + Vector3(0, 0, -0.036), Vector3(0.036, h * 0.78, 0.014), 5, Basis.IDENTITY, 4)
				s.made_of = Car.CHROME
	for it in what.get("lamps", []):
		_lamp(s, what, it, -1)
	_bumper(s, what, -1)
	# Mirrors on the doors.
	var at: Vector3 = Vector3(what.half.x + 0.07, belt(what) + 0.07, what.hole[0] + 0.16)
	for side in [-1.0, 1.0]:
		s.made_of = Car.CHROME if what.bumper[2] == "chrome" else Car.TRIM
		s.pipe(PackedVector3Array([Vector3(side * (what.half.x - 0.06), belt(what) - 0.03, at.z), Vector3(side * at.x, at.y, at.z)]), 0.011, 6)
		s.block(Vector3(side * at.x, at.y + 0.02, at.z), Vector3(0.075, 0.048, 0.030), 3.5, Basis(Vector3.UP, side * 0.15), 6)

static func _back(s: Solids, what: Dictionary) -> void:
	for it in what.tails:
		_lamp(s, what, it, 1)
	_bumper(s, what, 1)
	s.made_of = Car.CHROME
	for x in what.pipes:
		_turned(s, face(what, x, Car._run(what.low, what.half.y) + 0.015, 1) + Vector3(0, -0.01, 0.05), 1, PackedVector2Array([Vector2(-0.10, 0.030), Vector2(0.006, 0.033), Vector2(0.0, 0.039), Vector2(-0.24, 0.037)]), 16)

## What only one of them has.
static func _extra(s: Solids, what: Dictionary, name_: String) -> void:
	var half: Vector3 = what.roof[0] if what.has("roof") else Vector3.ZERO
	var mid: Vector3 = what.roof[1] if what.has("roof") else Vector3.ZERO
	var top := mid + Vector3(0, half.y + 0.03, (what.roof[2] - what.roof[3]) / 2 if what.has("roof") else 0.0)    # The middle of the roof.
	s.also = 0.0
	match name_:
		"horn":          # A loudspeaker that could fill a stadium.
			s.made_of = Car.RIM
			s.paint = Color(0.62, 0.63, 0.64)
			_turned(s, top + Vector3(0, 0.25, -0.10), -1, PackedVector2Array([Vector2(0.02, 0.0), Vector2(0.06, 0.05), Vector2(0.10, 0.09), Vector2(0.34, 0.24), Vector2(0.35, 0.26), Vector2(0.10, 0.12), Vector2(-0.16, 0.11), Vector2(-0.18, 0.0)]), 28)
			s.made_of = Car.TRIM
			s.block(top + Vector3(0, 0.07, 0), Vector3(0.07, 0.08, 0.14), 8, Basis.IDENTITY, 2)
		"taxi":
			s.made_of = Car.WHITE_LAMP
			s.also = 0.42
			s.paint = Color(1.0, 0.66, 0.10)
			s.block(top + Vector3(0, 0.085, 0), Vector3(0.24, 0.075, 0.065), 5, Basis.IDENTITY, 5)
		"popups":
			for side in [-1.0, 1.0]:
				var at := Vector3(side * 0.60, Car._run(what.top, -1.80) + 0.055, -1.80)
				s.made_of = Car.CALIPER
				s.paint = Color(0.66, 0.66, 0.64)
				s.block(at, Vector3(0.150, 0.078, 0.11), 8, Basis.IDENTITY, 4)
				s.made_of = Car.WHITE_LAMP
				s.also = 1.0
				s.paint = Color(1.0, 0.92, 0.76)
				s.block(at + Vector3(0, 0.004, -0.108), Vector3(0.125, 0.056, 0.010), 8, Basis.IDENTITY, 3)
				s.also = 0.0
			s.made_of = Car.DARK
			for k in 7:
				s.block(face(what, lerpf(-0.60, 0.60, (k + 0.5) / 7.0), 0.56, -1) + Vector3(0, 0, -0.004), Vector3(0.095, 0.035, 0.014), 10, Basis.IDENTITY, 2)
			s.made_of = Car.CALIPER
			s.paint = Color(0.90, 0.30, 0.02)
			for side in [-1.0, 1.0]:
				s.block(face(what, side * 0.69, 0.56, -1) + Vector3(0, 0, -0.004), Vector3(0.060, 0.032, 0.014), 8, Basis.IDENTITY, 2)
		"lip":
			s.made_of = Car.TRIM
			s.block(Vector3(0, Car._run(what.top, what.half.y) + 0.035, what.half.y - 0.10), Vector3(what.half.x * 0.86, 0.016, 0.085), 5, Basis(Vector3.RIGHT, -0.25), 6)
		"bullets":
			s.made_of = Car.CHROME
			for side in [-1.0, 1.0]:
				_turned(s, face(what, side * 0.40, 0.50, -1) + Vector3(0, 0, -0.03), -1, PackedVector2Array([Vector2(0.20, 0.0), Vector2(0.17, 0.045), Vector2(0.10, 0.075), Vector2(0.0, 0.095), Vector2(-0.06, 0.095)]), 20)
		"fins":
			for side in [-1.0, 1.0]:
				s.made_of = Car.PAINT
				var x: float = side * (what.half.x - 0.13)
				var end: float = what.half.y - 0.02
				var under := []       # How high the body is along its foot.
				for k in 31:
					under.append(deck(what, x, lerpf(0.70, end, k / 30.0)))
				_bent(s, func(q: Vector3) -> Vector3:
					var t := (q.z + 1) / 2
					var h := (q.y + 1) / 2
					var z := lerpf(0.75, end + 0.10 * h * t, t)
					return Vector3(x + q.x * lerpf(0.085, 0.032, h), _along(under, (minf(z, end) - 0.70) / (end - 0.70)) - 0.07 + h * (0.06 + 0.25 * pow(t, 1.6)), z), 5.0, Vector3i(6, 6, 26))
				s.made_of = Car.RED_LAMP
				s.also = 1.0
				for up in [0.03, 0.11]:
					_turned(s, Vector3(x, deck(what, x, end) + up, end + 0.05 + up * 0.35), 1, PackedVector2Array([Vector2(0.075, 0.0), Vector2(0.050, 0.020), Vector2(0.0, 0.034)]), 16)
				s.also = 0.0
		"longhorns":
			s.made_of = Car.CALIPER
			s.paint = Color(0.90, 0.84, 0.70)
			for side in [-1.0, 1.0]:
				var path := PackedVector3Array()
				var thick := []
				for k in 9:
					var t := k / 8.0
					path.append(Vector3(side * (0.10 + 0.78 * sin(t * 1.35)), 1.235 + 0.02 * sin(t * PI) + 0.34 * t * t, -2.42 - 0.10 * sin(t * PI)))
					thick.append(lerpf(0.058, 0.010, t))
				s.pipe(path, thick, 10)
			s.paint = Color(0.20, 0.09, 0.04)
			s.block(Vector3(0, 1.225, -2.42), Vector3(0.13, 0.060, 0.065), 3, Basis.IDENTITY, 6)
		"roofbar":
			s.made_of = Car.CHROME
			s.pipe(PackedVector3Array([Vector3(-0.72, top.y + 0.05, top.z - 0.05), Vector3(0.72, top.y + 0.05, top.z - 0.05)]), 0.022, 6)
			for x in [-0.54, -0.18, 0.18, 0.54]:
				s.made_of = Car.TRIM
				_turned(s, Vector3(x, top.y + 0.135, top.z - 0.06), -1, PackedVector2Array([Vector2(0.05, 0.072), Vector2(0.045, 0.084), Vector2(-0.05, 0.05), Vector2(-0.06, 0.0)]), 16)
				s.made_of = Car.WHITE_LAMP
				s.also = 0.8
				s.paint = Color(1.0, 0.88, 0.62)
				_coin(s, Vector3(x, top.y + 0.135, top.z - 0.105), 0.072, -1)
				s.also = 0.0
		"bike":          # On its rack, along the roof.
			s.made_of = Car.CHROME
			for z in [-0.34, 0.34]:
				s.pipe(PackedVector3Array([Vector3(-half.x * 0.86, top.y + 0.02, top.z + z), Vector3(half.x * 0.86, top.y + 0.02, top.z + z)]), 0.016, 6)
			var hub := [Vector3(0.10, top.y + 0.36, top.z - 0.52), Vector3(0.10, top.y + 0.36, top.z + 0.50)]
			for at in hub:
				s.made_of = Car.CANVAS
				var ring := PackedVector3Array()
				for k in 28:
					ring.append(at + Vector3(0, sin(TAU * k / 28), cos(TAU * k / 28)) * 0.32)
				s.pipe(ring, 0.018, 6, true)
				s.made_of = Car.CHROME
				for k in 10:
					var way := Vector3(0, sin(TAU * k / 10), cos(TAU * k / 10))
					s.pipe(PackedVector3Array([at + way * 0.02, at + way * 0.31]), 0.0035, 4)
			s.made_of = Car.CALIPER
			s.paint = Color(0.012, 0.014, 0.018)
			var crank: Vector3 = hub[1] + Vector3(0, -0.02, -0.46)
			var seat: Vector3 = hub[1] + Vector3(0, 0.42, -0.26)
			var head: Vector3 = hub[0] + Vector3(0, 0.44, 0.15)
			for it in [[hub[0], head], [head, crank], [head + Vector3(0, -0.10, 0.03), crank.lerp(seat, 0.5)], [crank, seat], [crank, hub[1]], [hub[1], crank.lerp(seat, 0.72)], [head, head + Vector3(0, 0.12, 0.03)]]:
				s.pipe(PackedVector3Array(it), 0.016, 6)
			s.pipe(PackedVector3Array([head + Vector3(-0.24, 0.10, 0.20), head + Vector3(-0.20, 0.13, 0.03), head + Vector3(0.20, 0.13, 0.03), head + Vector3(0.24, 0.10, 0.20)]), 0.013, 6)
			s.block(seat + Vector3(0, 0.04, 0), Vector3(0.075, 0.03, 0.12), 3, Basis.IDENTITY, 5)
			s.paint = Color(0.42, 0.24, 0.08)      # With a basket.
			s.block(head + Vector3(0, 0.05, -0.20), Vector3(0.14, 0.095, 0.11), 7, Basis.IDENTITY, 4)
		"whiskers":
			s.made_of = Car.CHROME
			for side in [-1.0, 1.0]:
				s.pipe(PackedVector3Array([face(what, side * 0.06, 0.585, -1) + Vector3(0, 0, -0.012), face(what, side * 0.20, 0.575, -1) + Vector3(0, 0, -0.012), face(what, side * 0.34, 0.555, -1) + Vector3(0, 0, -0.012)]), [0.016, 0.012, 0.005], 6)
			s.block(face(what, 0, 0.59, -1) + Vector3(0, 0, -0.012), Vector3(0.052, 0.034, 0.016), 3, Basis.IDENTITY, 5)

## What hangs from the mirror, around the point where it is tied. Null if nothing does.
static func charm(what: Dictionary) -> ArrayMesh:
	var s := Solids.new()
	s.made_of = Car.CALIPER
	if "pine" in what.get("extras", []):
		s.paint = Color(0.02, 0.30, 0.07)
		for k in 3:
			var y := -0.055 - 0.032 * k
			var w := 0.018 + 0.009 * k
			for way in [1.0, -1.0]:
				var a := Vector3(0, y + 0.030, 0.003 * way)
				s.plate(a, Vector3(-w * way, y - 0.015, 0.003 * way), Vector3(w * way, y - 0.015, 0.003 * way), a)
		s.block(Vector3(0, -0.148, 0), Vector3(0.007, 0.016, 0.003), 8, Basis.IDENTITY, 2)
	elif "bead" in what.get("extras", []):
		for it in [[Color(0.01, 0.04, 0.42), 0.042, 0.0], [Color(0.90, 0.92, 0.95), 0.027, 0.003], [Color(0.10, 0.42, 0.85), 0.018, 0.006], [Color(0.0, 0.0, 0.01), 0.009, 0.009]]:
			s.paint = it[0]
			for way in [-1.0, 1.0]:
				_coin(s, Vector3(0, -0.13, it[2] * way), it[1], way, 0.006)
	else:
		return null
	s.paint = Color(0.5, 0.5, 0.5)
	s.pipe(PackedVector3Array([Vector3.ZERO, Vector3(0, -0.03 if "pine" in what.get("extras", []) else -0.09, 0)]), 0.002, 4)
	return s.mesh()

static func wheel(kind: String) -> ArrayMesh:
	var key := "wheel " + kind
	if _made.has(key):
		return _made[key]
	var what: Dictionary = KINDS[kind]
	var tone: Color = what.wheel[1]
	var s: Solids
	var spokes: int = {five = 10, eight = 16, mesh = 28, wire = 36}.get(what.wheel[0], 0)
	if spokes:
		s = Car.wheel(tone, spokes, 0.262)
	else:
		s = Solids.new()
		s.made_of = Car.RUBBER
		s.turned(PackedVector2Array([Vector2(0.125, 0.255), Vector2(0.142, 0.275), Vector2(0.142, 0.325), Vector2(0.120, 0.352), Vector2(0.09, Car.ROLLS),
			Vector2(-0.09, Car.ROLLS), Vector2(-0.120, 0.352), Vector2(-0.142, 0.325), Vector2(-0.142, 0.24)]), 36)
		s.made_of = Car.RIM
		s.paint = tone
		s.turned(PackedVector2Array([Vector2(0.066, 0.0), Vector2(0.080, 0.11), Vector2(0.050, 0.17), Vector2(0.082, 0.235), Vector2(0.126, 0.252), Vector2(0.126, 0.262)]), 36)
		s.made_of = Car.CHROME
		var r := 0.185 if what.wheel[0] == "cap" else 0.085
		s.turned(PackedVector2Array([Vector2(0.125, 0), Vector2(0.120, r * 0.5), Vector2(0.104, r * 0.85), Vector2(0.072, r)]), 24)
	if what.get("white", false):
		s.made_of = Car.CALIPER
		s.paint = Color(0.86, 0.86, 0.83)
		s.turned(PackedVector2Array([Vector2(0.1435, 0.276), Vector2(0.1435, 0.322)]), 36)
	_made[key] = s.mesh()
	return _made[key]

## Where a wheel's hub is, from the middle.
static func track(what: Dictionary, back: bool) -> float:
	return Car.flank(what, what.roll + 0.20, what.axles.y if back else what.axles.x) - (0.24 if back and what.get("skirts", false) else 0.145)

## Cameras for a ride along, from within: [from, to, lens]. `t` is how many bars it has run.
static func inside(what: Dictionary, t := 0.0) -> Dictionary:
	var at := places(what)
	var eyes: float = at.low + 0.66 * at.size
	var out := -signf(at.driver.x)      # To the side of who rides along.
	var wind: float = what.hole[0]
	return {
		# Over the front seats, under the roof: the dash, the wheel, and all that flies by ahead.
		dash = [Vector3(out * 0.02, at.top - 0.115, minf(at.front + 0.50, what.hole[1] - 0.10) - 0.05 * t), Vector3(at.driver.x * 0.10, at.top - 0.56, wind - 1.0), 68.0],
		# On the dash, looking back into all their faces.
		faces = [Vector3(out * 0.05, eyes + 0.06, wind + 0.10 + 0.02 * t), Vector3(0, eyes - 0.07, at.rear), 80.0],
		# From the other window, across whoever rides along, at the one who drives.
		rider = [Vector3(out * (at.x + 0.27 - 0.05 * t), eyes + 0.11, at.front - 0.50), Vector3(at.driver.x * 1.05, eyes - 0.07, at.front - 0.06), 66.0]}

## Who is in it, as a litter wants it: [where, coat, phase, what it has, what its paws do].
static func crew(what: Dictionary) -> Array:
	var at := places(what)
	var list := []      # [where, size, which way it looks, how far it leans out]
	var side := signf(at.driver.x)
	list.append([at.driver, at.size, 0.0, 0.0])
	if what.crew[0] > 1:
		list.append([Vector3(-at.driver.x, at.low, at.front), at.size * 0.96, 0.25 * side, 0.0])
	var w: float = (what.roof[0].x if what.has("roof") else what.half.x - 0.24) - 0.24
	for k in what.crew[1]:
		var x: float = [[0.0], [-at.x, at.x], [-w, 0.0, w]][what.crew[1] - 1][k]
		list.append([Vector3(x, at.low + (0.055 if what.get("open", false) else 0.0), at.rear), at.size * 0.94, -x * 0.7, 0.0])
	for k in what.crew[2]:            # On the sill of a window, legs inside.
		var out := side if k == 1 else -side
		var z: float = what.doors[1] + 0.36 if what.doors[1] < NONE else (what.doors[0] + what.doors[2]) / 2 + 0.20
		list.append([Vector3(out * (what.half.x - 0.06), at.sill - 0.10, z - 0.10 * k), 0.84, -out * (1.05 + 0.25 * k), out * 0.24])
	for k in what.crew[3]:
		if what.has("bed"):
			var mid: float = (what.bed[0] + what.bed[1]) / 2
			var deep: float = (what.bed[1] - what.bed[0]) / 2
			var spot: Array = [[-0.42, -0.45], [0.42, -0.45], [-0.46, 0.42], [0.46, 0.42], [0.0, 0.02]][k]
			list.append([Vector3(spot[0], bed_floor(what) + (0.22 if k == 4 else 0.06), mid + spot[1] * deep), 0.92, -spot[0] * 0.8, 0.0])
		else:                         # Standing on the seats, out of the roof.
			list.append([Vector3((k - 1) * 0.35, at.sill + 0.06, at.front + 0.44 - 0.10 * absf(k - 1)), 0.74, (1 - k) * 0.5, 0.0])
	for k in what.crew[4]:
		var z: float = what.hole[1] + 0.13
		var y: float = Car._run(what.top, z) + 0.05
		var x: float = [0.0, -0.5, 0.5][k]
		if what.has("roof"):
			var fast: bool = what.roof[3] > 0.8 or what.half.y < 1.7        # No trunk to sit on: then on the roof.
			z = what.roof[1].z + (what.roof[2] - what.roof[3]) / 2 + 0.12 if fast else what.hole[1] + 0.48
			y = what.roof[1].y + what.roof[0].y + 0.01 if fast else Car._run(what.top, z) - 0.01
		list.append([Vector3(x, y, z), 0.94 if k else 1.0, -x * 1.1, 0.0])
	var looks := [[1, Kitten.HAS_SHADES, Kitten.DRIVE], [2, Kitten.HAS_CHAIN, Kitten.CHEER], [3, 0, Kitten.CHEER], [0, Kitten.HAS_HAT, Kitten.CHEER], [4, 0, Kitten.CHEER],
		[7, Kitten.HAS_SHADES + Kitten.HAS_CHAIN, Kitten.CHEER], [6, Kitten.HAS_PHONE, Kitten.FILM], [5, 0, Kitten.CHEER]]
	var out := []
	for k in list.size():
		var it: Array = list[k]
		out.append([Transform3D((Basis(Vector3.BACK, -it[3]) * Basis(Vector3.UP, it[2])).scaled(Vector3.ONE * it[1]), it[0]), looks[k][0], 0.07 + 0.131 * k, looks[k][1], looks[k][2]])
	return out
