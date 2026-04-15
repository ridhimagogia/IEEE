from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

# ---------- prediction ----------

def predict_traffic(duration, distance):
    if distance == 0:
        return "low"
    
    ratio = duration / distance
    if ratio > 2.5:
        return "high"
    elif ratio > 1.5:
       return "medium"
    return "low"

# ---------- OpenRouteService ----------

def get_distance_data(source, destination):
    dist_api_key = "eyJvcmciOiI1YjNjZTM1OTc4NTExMTAwMDFjZjYyNDgiLCJpZCI6ImExNGE4MWFmN2MxOTRiZDI4ZmNmZDMxMDc1MTlmYjBkIiwiaCI6Im11cm11cjY0In0="

    # Step 1: Get coordinates
    geo_url_1 = f"https://api.openrouteservice.org/geocode/search?api_key={dist_api_key}&text={source}"
    geo_url_2 = f"https://api.openrouteservice.org/geocode/search?api_key={dist_api_key}&text={destination}"

    res1 = requests.get(geo_url_1)
    res2 = requests.get(geo_url_2)

    if res1.status_code != 200 or res2.status_code != 200:
        return None, None

    data1 = res1.json()
    data2 = res2.json()

    try:
        start = data1["features"][0]["geometry"]["coordinates"]
        end = data2["features"][0]["geometry"]["coordinates"]
    except:
        return None, None

    # Step 2: Get route
    route_url = f"https://api.openrouteservice.org/v2/directions/driving-car?api_key={dist_api_key}&start={start[0]},{start[1]}&end={end[0]},{end[1]}"

    route_res = requests.get(route_url)

    if route_res.status_code != 200:
        return None, None

    route_data = route_res.json()
    print("Route API response:", route_data)

    try:
        summary = route_data["features"][0]["properties"]["summary"]

        distance = summary["distance"] / 1000  
        duration = summary["duration"] / 60   

        return distance, duration

    except:
        return None, None
    
# ---------- weather ----------

def get_weather(city):
    weather_api_key = "782946c7a86d87acc634a398a0851d73"

    # safer city extraction
    city = city.split(",")[0]

    url = f"https://api.openweathermap.org/data/2.5/weather?q={city}&appid={weather_api_key}&units=metric"

    response = requests.get(url)

    if response.status_code != 200:
        print("Weather API error")
        return "clear"

    data = response.json()
    print("Weather API response:", data)  

    try:
        weather = data["weather"][0]["main"].lower()

        if "rain" in weather:
            return "rain"
        return "clear"

    except:
        return "clear"

# ---------- calculations ----------

def calculate_delay(base_time, traffic, road_type, weather):
    delay = 0  # start with no extra delay
    
    if traffic == "high":
        delay += base_time * 0.7   
    elif traffic == "medium":
        delay += base_time * 0.3   
    
    if road_type == "city":
        delay += base_time * 0.2  
    
    if weather == "rain":
        delay += base_time * 0.2   
    
    return round(delay, 2)

def calculate_safety(weather, time_of_day, area_risk):
    score = 100
    valid_times = ["day", "night"]
    if time_of_day not in valid_times:
        time_of_day = "day"

    if weather == "rain":
        score -= 20
    if time_of_day == "night":
        score -= 25
    if area_risk == "high":
        score -= 30

    return score

# ---------- decision ----------

def calculate_score(route, mode):
    if mode == "fast":
        return -route["delay"]        
    elif mode == "safe":
        return route["safety"]           

def choose_best(routes, mode):
    for route in routes:
        if mode == "fast":
            route["score"] = -route["delay"]           
        elif mode == "safe":
            route["score"] = route["safety"]           

    if mode == "safe":
        return max(routes, key=lambda x: x["score"])  
    else:
        return min(routes, key=lambda x: x["score"])  
# ---------- api ----------

@app.route('/')
def home():
    return render_template("index.html")


@app.route('/get-routes', methods=['POST'])
def get_routes():
    data = request.json

    source = data.get("source")
    destination = data.get("destination")
    mode = data.get("mode")
    time_of_day = data.get("time")

    if not source or not destination:
       return jsonify({"error": "Missing source or destination"}), 400

    # weather based on source
    weather = get_weather(source)

    distance, base_time = get_distance_data(source, destination)

    if distance is None or base_time is None:
        return jsonify({"error": "Failed to fetch route data"}), 500

    traffic = predict_traffic(base_time, distance)

    routes = [
        {
            "name": "Route A",
            "distance": distance,
            "base_time": base_time,
            "road_type": "city",
            "area_risk": "high"
        },
        {
            "name": "Route B",
            "distance": distance * 1.2,
            "base_time": base_time * 1.1,
            "road_type": "highway",
            "area_risk": "low"
        }
    ]

    for route in routes:
        route_traffic = predict_traffic(route["base_time"], route["distance"])
        route["traffic"] = route_traffic
        route["delay"] = calculate_delay(route["base_time"], route_traffic, route["road_type"], weather)
        route["safety"] = calculate_safety(weather, time_of_day, route["area_risk"])

    best = choose_best(routes, mode)

    reason = f"{best['name']} selected due to better balance of time and safety."

    return jsonify({
        "best_route": best,
        "reason": reason,
        "all_routes": routes
    })


if __name__ == '__main__':
    app.run(debug=True)