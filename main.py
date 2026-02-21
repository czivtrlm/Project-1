from flask import Flask, request, jsonify, render_template, redirect, url_for
from datetime import datetime, timezone
import os, uuid
from werkzeug.utils import secure_filename
from google.cloud import datastore, storage

ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")
BUCKET_NAME = "wkwktangshi"
app = Flask(__name__)
datastore_client = datastore.Client()
storage_client = storage.Client()



def time_ago(dt):
    now = datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)

    seconds = int((now - dt).total_seconds())
    if seconds < 60:
        return "just now"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} min ago"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    days = hours // 24
    return f"{days} day{'s' if days != 1 else ''} ago"

app.jinja_env.filters["time_ago"] = time_ago

PAGE_SIZE = 5

@app.route("/", methods=["GET"])
def home():
    query = datastore_client.query(kind="Item")
    query.order = ["-created_at"]
    items = []
    for entity in query.fetch(limit=PAGE_SIZE):
        item = dict(entity)
        item["id"] = entity.key.id
        items.append(item)
    return render_template("home.html", items=items)


@app.route("/posts", methods=["GET"])
def posts():
    query = datastore_client.query(kind="Item")
    query.order = ["-created_at"]

    items = []
    for entity in query.fetch():  # fetch all
        item = dict(entity)
        item["id"] = entity.key.id
        items.append(item)

    return render_template("posts.html", items=items)




@app.route('/create', methods=['POST'])
def create():
    try:
        if not BUCKET_NAME:
            return "BUCKET_NAME env var not set", 500

        name = request.form.get('name')
        caption = request.form.get('caption')
        description = request.form.get('description')
        created_at = datetime.now(timezone.utc)

        image_url = None
        photo = request.files.get('photo')

        if photo and photo.filename:
            filename = secure_filename(photo.filename)
            ext = os.path.splitext(filename)[1].lower()

            if ext not in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
                return "Unsupported file type", 400

            blob_name = f"uploads/{uuid.uuid4().hex}{ext}"
            bucket = storage_client.bucket(BUCKET_NAME)
            blob = bucket.blob(blob_name)

            blob.upload_from_file(photo, content_type=photo.content_type)

            # make public + use official public URL ?
            image_url = f"https://storage.googleapis.com/{BUCKET_NAME}/{blob_name}"


        key = datastore_client.key('Item')
        entity = datastore.Entity(key=key)
        entity.update({
            'name': name,
            'caption': caption,
            'description': description,
            'created_at': created_at,
            'image_url': image_url,
        })
        datastore_client.put(entity)

        return redirect(url_for('home'))

    except Exception as e:
        return f"Error: {str(e)}", 500



@app.route('/view/<int:item_id>')
def view_item(item_id):
    """Display individual item page"""
    key = datastore_client.key('Item', item_id)
    entity = datastore_client.get(key)

    if not entity:
        return "Item not found", 404

    item = dict(entity)

    item['id'] = entity.key.id
    return render_template('view_item.html', item=item)

@app.route("/admin", methods=["GET"])
def admin_page():
    if not app.debug:
        return "Not allowed", 403
    return render_template("admin.html")

@app.route("/admin/wipe", methods=["POST"])
def wipe_items():
    if not app.debug:
        return "Not allowed", 403

    token = request.form.get("token", "")
    if token != ADMIN_TOKEN:
        return "Forbidden", 403

    query = datastore_client.query(kind="Item")
    query.keys_only()
    keys = list(query.fetch())
    if keys:
        datastore_client.delete_multi(keys)

    return redirect(url_for("admin_page"))

@app.route("/create", methods=["GET"])
def create_page():
    return render_template("create.html")

if __name__ == "__main__":
    # This is used when running locally only. When deploying to Google App
    # Engine, a webserver process such as Gunicorn will serve the app. This
    # can be configured by adding an `entrypoint` to app.yaml.
    # Flask's development server will automatically serve static files in
    # the "static" directory. See:
    # http://flask.pocoo.org/docs/1.0/quickstart/#static-files. Once deployed,
    # App Engine itself will serve those files as configured in app.yaml.
    app.run(host="127.0.0.1", port=8080, debug=True)