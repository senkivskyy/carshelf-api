from flask import Flask, jsonify, request, render_template, redirect, url_for, flash
from datetime import datetime
from models import db, Vehicle, MaintenanceItem, compute_next_due
import vpic

def create_app():
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///carshelf.db"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SECRET_KEY"] = "dev-secret-change-me"

    db.init_app(app)

    with app.app_context():
        db.create_all()

    # -------------------------
    # Pretty UI routes
    # -------------------------
    @app.get("/")
    def home():
        return render_template("index.html")

    @app.get("/browse")
    def browse():
        makes = vpic.list_makes()
        selected_make = request.args.get("make", "").strip()
        models = vpic.models_for_make(selected_make) if selected_make else []
        return render_template("browse.html", makes=makes, selected_make=selected_make, models=models)

    @app.get("/garage")
    def garage():
        vehicles = Vehicle.query.order_by(Vehicle.id.desc()).all()
        return render_template("garage.html", vehicles=vehicles)

    @app.post("/garage/add")
    def garage_add():
        make = (request.form.get("make") or "").strip()
        model = (request.form.get("model") or "").strip()
        year_raw = (request.form.get("year") or "").strip()
        nickname = (request.form.get("nickname") or "").strip()

        if not make or not model:
            flash("Make and model are required.", "error")
            return redirect(url_for("garage"))

        year = None
        if year_raw:
            try:
                year = int(year_raw)
                if year < 1886 or year > 2100:
                    raise ValueError
            except ValueError:
                flash("Year must be a realistic number (e.g., 2018).", "error")
                return redirect(url_for("garage"))

        v = Vehicle(make=make, model=model, year=year, nickname=nickname or None)
        db.session.add(v)
        db.session.commit()

        flash("Vehicle added to your garage.", "success")
        return redirect(url_for("vehicle_detail", vehicle_id=v.id))

    @app.get("/vehicles/<int:vehicle_id>")
    def vehicle_detail(vehicle_id):
        v = Vehicle.query.get_or_404(vehicle_id)
        items = MaintenanceItem.query.filter_by(vehicle_id=v.id).order_by(MaintenanceItem.id.desc()).all()
        # computed due info for display
        computed = [(it, compute_next_due(it)) for it in items]
        return render_template("vehicle_detail.html", vehicle=v, computed_items=computed)

    @app.post("/vehicles/<int:vehicle_id>/maintenance/add")
    def maintenance_add(vehicle_id):
        v = Vehicle.query.get_or_404(vehicle_id)

        title = (request.form.get("title") or "").strip()
        interval_miles = (request.form.get("interval_miles") or "").strip()
        last_miles = (request.form.get("last_miles") or "").strip()
        interval_days = (request.form.get("interval_days") or "").strip()
        last_date = (request.form.get("last_date") or "").strip()
        notes = (request.form.get("notes") or "").strip()

        if not title:
            flash("Maintenance title is required.", "error")
            return redirect(url_for("vehicle_detail", vehicle_id=v.id))

        def to_int(s):
            if not s:
                return None
            try:
                return int(s)
            except ValueError:
                return None

        im = to_int(interval_miles)
        lm = to_int(last_miles)
        idays = to_int(interval_days)

        parsed_date = None
        if last_date:
            try:
                parsed_date = datetime.strptime(last_date, "%Y-%m-%d").date()
            except ValueError:
                flash("Last date must be in YYYY-MM-DD format.", "error")
                return redirect(url_for("vehicle_detail", vehicle_id=v.id))

        item = MaintenanceItem(
            vehicle_id=v.id,
            title=title,
            interval_miles=im,
            last_miles=lm,
            interval_days=idays,
            last_date=parsed_date,
            notes=notes or None
        )
        db.session.add(item)
        db.session.commit()

        flash("Maintenance item added.", "success")
        return redirect(url_for("vehicle_detail", vehicle_id=v.id))

    @app.get("/vehicles/<int:vehicle_id>/next-due")
    def next_due_page(vehicle_id):
        v = Vehicle.query.get_or_404(vehicle_id)
        items = MaintenanceItem.query.filter_by(vehicle_id=v.id).all()
        computed = [(it, compute_next_due(it)) for it in items]

        # Pick “most urgent” by status (overdue > due_soon > ok > unknown), then by nearest due_date
        order = {"overdue": 3, "due_soon": 2, "ok": 1, "unknown": 0}

        def sort_key(pair):
            it, info = pair
            due_date = info["due_date"]
            # None due_date sorts last
            due_date_key = due_date.toordinal() if due_date else 10**9
            return (-order[info["status"]], due_date_key)

        computed_sorted = sorted(computed, key=sort_key)
        return render_template("next_due.html", vehicle=v, computed_sorted=computed_sorted)

    # -------------------------
    # API routes (JSON)
    # -------------------------
    @app.get("/v1")
    def api_root():
        return jsonify({
            "name": "CarShelf API",
            "endpoints": {
                "GET /v1/makes": "List all makes (from NHTSA vPIC)",
                "GET /v1/models?make=Toyota": "List models for a make",
                "GET /v1/vehicles": "List saved vehicles",
                "POST /v1/vehicles": "Save a vehicle to your garage",
                "POST /v1/vehicles/<id>/maintenance": "Add maintenance item",
                "GET /v1/vehicles/<id>/maintenance/next-due": "Next due maintenance for a vehicle",
            }
        })

    @app.get("/v1/makes")
    def api_makes():
        return jsonify({"results": vpic.list_makes()})

    @app.get("/v1/models")
    def api_models():
        make = (request.args.get("make") or "").strip()
        if not make:
            return jsonify({"error": "Query param 'make' is required"}), 400
        return jsonify({"make": make, "results": vpic.models_for_make(make)})

    @app.get("/v1/vehicles")
    def api_vehicles():
        vehicles = Vehicle.query.order_by(Vehicle.id.desc()).all()
        return jsonify({"results": [v.to_dict() for v in vehicles]})

    @app.post("/v1/vehicles")
    def api_create_vehicle():
        payload = request.get_json(silent=True) or {}
        make = (payload.get("make") or "").strip()
        model = (payload.get("model") or "").strip()
        year = payload.get("year")
        nickname = (payload.get("nickname") or "").strip() or None

        if not make or not model:
            return jsonify({"error": "make and model are required"}), 400

        if year is not None:
            try:
                year = int(year)
            except ValueError:
                return jsonify({"error": "year must be an integer"}), 400

        v = Vehicle(make=make, model=model, year=year, nickname=nickname)
        db.session.add(v)
        db.session.commit()
        return jsonify(v.to_dict()), 201

    @app.post("/v1/vehicles/<int:vehicle_id>/maintenance")
    def api_add_maintenance(vehicle_id):
        v = Vehicle.query.get_or_404(vehicle_id)
        payload = request.get_json(silent=True) or {}

        title = (payload.get("title") or "").strip()
        if not title:
            return jsonify({"error": "title is required"}), 400

        def to_int(x):
            if x is None or x == "":
                return None
            return int(x)

        interval_miles = to_int(payload.get("interval_miles"))
        last_miles = to_int(payload.get("last_miles"))
        interval_days = to_int(payload.get("interval_days"))

        last_date = payload.get("last_date")
        parsed_date = None
        if last_date:
            parsed_date = datetime.strptime(last_date, "%Y-%m-%d").date()

        item = MaintenanceItem(
            vehicle_id=v.id,
            title=title,
            interval_miles=interval_miles,
            last_miles=last_miles,
            interval_days=interval_days,
            last_date=parsed_date,
            notes=(payload.get("notes") or None)
        )
        db.session.add(item)
        db.session.commit()
        return jsonify(item.to_dict()), 201

    @app.get("/v1/vehicles/<int:vehicle_id>/maintenance/next-due")
    def api_next_due(vehicle_id):
        v = Vehicle.query.get_or_404(vehicle_id)
        items = MaintenanceItem.query.filter_by(vehicle_id=v.id).all()
        computed = []
        for it in items:
            info = compute_next_due(it)
            computed.append({
                "item": it.to_dict(),
                "computed": {
                    "due_miles": info["due_miles"],
                    "due_date": info["due_date"].isoformat() if info["due_date"] else None,
                    "status": info["status"]
                }
            })
        return jsonify({"vehicle": v.to_dict(), "results": computed})

    return app

if __name__ == "__main__":
    app = create_app()
    app.run(debug=True)
