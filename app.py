"""Local Django reconstruction of the project's presentation workflow."""
import csv
import io
from pathlib import Path
from threading import Lock

from django.conf import settings

if not settings.configured:
    settings.configure(
        SECRET_KEY="local-interview-demonstration",
        DEBUG=False,
        USE_TZ=True,
        TIME_ZONE="Asia/Kolkata",
        ALLOWED_HOSTS=["127.0.0.1", "localhost", "testserver"],
        ROOT_URLCONF=__name__,
        INSTALLED_APPS=["django.contrib.contenttypes", "django.contrib.auth", "django.contrib.sessions", "demo_records"],
        DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
        DATABASES={"default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": "file:cardiac_demo?mode=memory&cache=shared",
        }},
        LOGIN_URL="/login/",
        MIDDLEWARE=[
            "django.contrib.sessions.middleware.SessionMiddleware",
            "django.middleware.csrf.CsrfViewMiddleware",
            "django.contrib.auth.middleware.AuthenticationMiddleware",
        ],
        TEMPLATES=[{"BACKEND": "django.template.backends.django.DjangoTemplates",
                    "DIRS": [Path(__file__).parent / "templates"]}],
        DATA_UPLOAD_MAX_MEMORY_SIZE=2_000_000,
    )

from django import forms
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.management import execute_from_command_line
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path
from django.views.decorators.http import require_GET, require_POST, require_http_methods
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC
from sklearn.tree import DecisionTreeClassifier

TITLE = ("A Machine Learning Approach Using Statistical Models For Early Detection of "
         "Cardiac Arrest in Newborn Babies in the Cardiac Intensive Care Unit")
SEED = 42
# Examples are fictional. These bounds validate demo input format, not patient health.
FIELDS = {
    "age_in_days": ("Age in days", 0, 365, 8),
    "resting_bp": ("Resting blood pressure", 0, 300, 68),
    "max_hr": ("Maximum heart rate", 0, 350, 150),
    "oldpeak": ("Oldpeak", -20, 20, 0.2),
    "ca": ("CA", 0, 4, 0),
}
CATEGORIES = {
    "sex": ("Sex", ("F", "M"), "F"),
    "chest_pain_type": ("ChestPainType", ("ATA", "ASY", "NAP", "TA"), "ATA"),
    "resting_ecg": ("RestingECG", ("Normal", "ST", "LVH"), "Normal"),
    "exercise_angina": ("ExerciseAngina", ("N", "Y"), "N"),
    "st_slope": ("ST_Slope", ("Up", "Flat", "Down"), "Up"),
    "slp": ("SLP", ("0", "1", "2"), "1"),
    "thall": ("Thall", ("0", "1", "2", "3"), "1"),
}
COLUMNS = (*FIELDS, *CATEGORIES)
TARGET = "label"
CASE_WORKBOOK = Path(__file__).parent / "assets" / "fictional-patients.xlsx"
LOCK = Lock()
provider_required = user_passes_test(lambda user: user.is_staff)
STATE = {"models": {}, "run_id": None, "metrics": {}, "source": "", "test_count": 0}


class CaseForm(forms.Form):
    fid = forms.CharField(label="Case reference (FID)", max_length=32, required=False, initial="DEMO-01")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, (label, low, high, initial) in FIELDS.items():
            self.fields[name] = forms.FloatField(
                label=label, min_value=low, max_value=high, initial=initial,
                widget=forms.NumberInput(attrs={"step": "any"}),
            )
        for name, (label, choices, initial) in CATEGORIES.items():
            self.fields[name] = forms.ChoiceField(
                label=label, choices=[(value, value) for value in choices], initial=initial
            )


class TrainingForm(forms.Form):
    dataset = forms.FileField(
        label="Fictional training CSV (optional)", required=False,
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"}),
    )


def encode(row):
    values = [float(row[name]) for name in FIELDS]
    if not np.isfinite(values).all() or any(
        not low <= value <= high for value, (_, low, high, _) in zip(values, FIELDS.values())
    ):
        raise ValueError("A numeric field is missing, invalid, or outside the demo range.")
    for name, (_, options, _) in CATEGORIES.items():
        if row[name] not in options:
            raise ValueError(f"Invalid value in {name}.")
        values.extend(float(row[name] == choice) for choice in options)
    return values


def synthetic_records(count=500, seed=SEED, prefix='SIM'):
    rng = np.random.default_rng(seed)
    for index in range(count):
        latent = rng.normal()
        row = {
            "fid": f"{prefix}-{index + 1:03d}",
            "age_in_days": int(rng.integers(0, 28)),
            "resting_bp": round(float(rng.normal(68 - 5 * latent, 8)), 1),
            "max_hr": round(float(rng.normal(154 + 9 * latent, 16)), 1),
            "oldpeak": round(float(rng.normal(0.3 + 0.5 * latent, 0.8)), 2),
            "ca": int(rng.integers(0, 4)),
        }
        for name, (_, options, _) in CATEGORIES.items():
            row[name] = str(rng.choice(options))
        row[TARGET] = int(latent + rng.normal(0, 0.55) >= 0)
        yield row


def uploaded_records(file):
    try:
        text = file.read().decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError("Save the CSV as UTF-8 and try again.") from error
    reader = csv.DictReader(io.StringIO(text), strict=True)
    missing = set((*COLUMNS, TARGET)) - set(reader.fieldnames or ())
    if missing:
        raise ValueError("Missing CSV columns: " + ", ".join(sorted(missing)))
    if len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise ValueError("CSV column names must be unique.")
    return [{name: (value or "").strip() for name, value in row.items() if name is not None}
            for row in reader]


def database_cases():
    from demo_records.models import FictionalCase

    return [{"fid": row.reference, **row.readings, TARGET: row.label}
            for row in FictionalCase.objects.iterator()]


def workbook_cases():
    from openpyxl import load_workbook

    workbook = load_workbook(CASE_WORKBOOK, read_only=True, data_only=True)
    try:
        rows = workbook["Fictional cases"].iter_rows(min_row=6, min_col=2, max_col=15, values_only=True)
        headers = next(rows)
        expected = ("fid", *COLUMNS, TARGET)
        if headers != expected:
            raise ValueError("Unexpected fictional workbook columns.")
        for values in rows:
            if values[0]:
                yield dict(zip(expected, values))
    finally:
        workbook.close()


def seed_workbook_cases():
    from demo_records.models import FictionalCase

    records = list(workbook_cases())
    references = [row["fid"] for row in records]
    if len(records) != 100 or len(set(references)) != 100:
        raise ValueError("The fictional workbook must contain 100 unique case IDs.")
    for row in records:
        encode(row)
        if row[TARGET] not in (0, 1):
            raise ValueError("Invalid fictional training label.")
    FictionalCase.objects.bulk_create([
        FictionalCase(reference=row["fid"], readings={name: row[name] for name in COLUMNS},
                      label=row[TARGET])
        for row in records
    ])


def prediction_history(run_id, user):
    from demo_records.models import Prediction

    records = Prediction.objects.filter(run_id=run_id)
    if not user.is_staff:
        records = records.filter(owner=user) if user.is_authenticated else records.none()
    return list(records.values("id", "reference", "label", "votes", "created_at"))


def fit(records, source):
    from demo_records.models import TrainingRun

    features = np.asarray([encode(row) for row in records])
    labels = np.asarray([str(row[TARGET]) for row in records])
    if set(labels) != {"0", "1"} or min(np.sum(labels == label) for label in ("0", "1")) < 5:
        raise ValueError("Include at least five rows of each label, 0 and 1.")
    train_x, test_x, train_y, test_y = train_test_split(
        features, labels.astype(int), test_size=0.20, random_state=SEED, stratify=labels
    )
    models = {
        "Artificial Neural Network": make_pipeline(
            StandardScaler(), MLPClassifier(hidden_layer_sizes=(16,), solver="lbfgs",
                                            max_iter=500, random_state=SEED)
        ),
        "Support Vector Machine": make_pipeline(StandardScaler(), LinearSVC(random_state=SEED)),
        "Logistic Regression": make_pipeline(StandardScaler(), LogisticRegression()),
        "Decision Tree Classifier": DecisionTreeClassifier(max_depth=5, random_state=SEED),
    }
    metrics = {}
    for name, model in models.items():
        predicted = model.fit(train_x, train_y).predict(test_x)
        tn, fp, _, _ = confusion_matrix(test_y, predicted, labels=[0, 1]).ravel()
        metrics[name] = {
            "accuracy": round(100 * accuracy_score(test_y, predicted), 1),
            "precision": round(100 * precision_score(test_y, predicted, zero_division=0), 1),
            "sensitivity": round(100 * recall_score(test_y, predicted, zero_division=0), 1),
            "specificity": round(100 * tn / (tn + fp), 1),
        }
    with LOCK:
        run = TrainingRun.objects.create(source=source, metrics=metrics, test_count=len(test_y))
        STATE.update(models=models, run_id=run.pk, metrics=metrics,
                     source=source, test_count=len(test_y))


def prepare_demo():
    from django.core.management import call_command

    from django.contrib.auth import get_user_model

    call_command("migrate", interactive=False, verbosity=0)
    users = get_user_model().objects
    users.create_user(username="demo-provider", is_staff=True)
    users.create_user(username="demo-remote-user")
    seed_workbook_cases()
    fit(database_cases(), "Excel simulation (100 cases)")


def screen(request, name, **context):
    with LOCK:
        snapshot = {**STATE, "history": prediction_history(STATE["run_id"], request.user)}
    return render(request, "dashboard.html", {
        "title": TITLE, "screen": name, "state": snapshot, "user": request.user, **context,
    })


@require_http_methods(["GET", "POST"])
def sign_in(request):
    from django.contrib.auth import get_user_model, login
    from django.contrib.auth.forms import AuthenticationForm

    form = AuthenticationForm(request, request.POST if request.method == "POST" else None)
    if request.method == "POST":
        demo_role = request.POST.get("demo_role")
        if demo_role in {"provider", "remote-user"}:
            user = get_user_model().objects.get(username=f"demo-{demo_role}")
        elif form.is_valid():
            user = form.get_user()
        else:
            return screen(request, "login", form=form)
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return redirect("training" if user.is_staff else "prediction")
    return screen(request, "login", form=form)


@require_http_methods(["GET", "POST"])
def register(request):
    from django.contrib.auth import login
    from django.contrib.auth.forms import UserCreationForm

    form = UserCreationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        login(request, form.save(), backend="django.contrib.auth.backends.ModelBackend")
        return redirect("profile")
    return screen(request, "register", form=form)


@require_POST
def sign_out(request):
    from django.contrib.auth import logout

    logout(request)
    return redirect("login")


@login_required
@require_GET
def profile(request):
    return screen(request, "profile")


@provider_required
@require_GET
def remote_users(request):
    from django.contrib.auth import get_user_model

    users = get_user_model().objects.filter(is_staff=False).order_by("username")
    return screen(request, "users", remote_users=users)


@login_required
@require_http_methods(["GET", "POST"])
def prediction(request):
    from demo_records.models import FictionalCase, Prediction

    reference = request.GET.get("case", "").strip().upper()
    selected = FictionalCase.objects.filter(reference=reference).first() if reference else None
    lookup_error = "No matching fictional Patient ID. Try PAT-001 through PAT-100." if reference and not selected else ""
    initial = {"fid": selected.reference, **selected.readings} if selected else None
    form = CaseForm(request.POST if request.method == "POST" else None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            values = [encode(form.cleaned_data)]
        except ValueError as error:
            form.add_error(None, str(error))
        else:
            with LOCK:
                votes = {name: int(model.predict(values)[0]) for name, model in STATE["models"].items()}
                if votes:
                    # The named demo model determines the displayed result; show every model's vote.
                    result = {"reference": form.cleaned_data["fid"] or "Demo case",
                              "label": votes["Logistic Regression"], "votes": votes}
                    saved = Prediction.objects.create(run_id=STATE["run_id"], owner=request.user, **result)
                    return redirect("patient_result", prediction_id=saved.pk)
                else:
                    form.add_error(None, "Train the models before submitting a prediction.")
    return screen(request, "predict", form=form, case_query=reference, lookup_error=lookup_error)


@login_required
@require_GET
def patient_result(request, prediction_id):
    from demo_records.models import Prediction

    allowed = Prediction.objects.all() if request.user.is_staff else Prediction.objects.filter(owner=request.user)
    prediction = get_object_or_404(allowed, pk=prediction_id)
    positive = sum(prediction.votes.values())
    total = len(prediction.votes)
    short_names = {
        "Artificial Neural Network": "ANN",
        "Support Vector Machine": "SVM",
        "Logistic Regression": "Logistic regression",
        "Decision Tree Classifier": "Decision tree",
    }
    return screen(request, "patient_result", result=prediction, patient_charts={
        "positive": positive, "negative": total - positive,
        "models": [[short_names[name], vote] for name, vote in prediction.votes.items()],
    })


@provider_required
@require_http_methods(["GET", "POST"])
def training(request):
    form = TrainingForm(request.POST if request.method == "POST" else None,
                        request.FILES if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        file = form.cleaned_data["dataset"]
        try:
            rows = uploaded_records(file) if file else database_cases()
            source = f"Uploaded fictional CSV ({len(rows)} rows)" if file else "Excel simulation (100 cases)"
            fit(rows, source)
        except (ValueError, csv.Error, KeyError, TypeError) as error:
            form.add_error("dataset", str(error))
        else:
            return redirect("training")
    return screen(request, "train", form=form)


@login_required
@require_GET
def reports(request):
    return screen(request, "reports")


@provider_required
@require_GET
def accuracy_chart(request):
    return screen(request, "accuracy_chart")


@provider_required
@require_GET
def provider_ratio(request):
    labels = [row["label"] for row in prediction_history(STATE["run_id"], request.user)]
    positive = sum(labels)
    negative = len(labels) - positive
    return screen(request, "provider_ratio", patient_charts={
        "positive": positive, "negative": negative,
        "models": [["Positive cases", positive], ["Negative cases", negative]],
    })


@require_GET
def reference_background(request):
    asset = Path(__file__).parent / "assets" / "interface-reference.png"
    return FileResponse(asset.open("rb"), content_type="image/png")


def attach_csv(filename, header, rows):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(header)
    writer.writerows(rows)
    return response


@require_GET
def download(request, kind):
    if kind == "metrics" and not request.user.is_staff:
        return redirect("login")
    if kind == "predictions" and not request.user.is_authenticated:
        return redirect("login")
    with LOCK:
        if kind == "excel":
            return FileResponse(CASE_WORKBOOK.open("rb"), as_attachment=True,
                                filename="fictional-patients.xlsx")
        if kind == "sample":
            return attach_csv("simulated-training.csv", ["fid", *COLUMNS, TARGET],
                              ([row["fid"], *(row[key] for key in COLUMNS), row[TARGET]]
                               for row in database_cases()))
        if kind == "metrics":
            return attach_csv("model-comparison.csv",
                              ["model", "test cases", "accuracy", "precision", "sensitivity", "specificity"],
                              ([name, STATE["test_count"], row["accuracy"], row["precision"], row["sensitivity"], row["specificity"]]
                               for name, row in STATE["metrics"].items()))
        if kind == "predictions":
            rows = []
            for row in prediction_history(STATE["run_id"], request.user):
                reference = row["reference"]
                if reference.startswith(("=", "-", "+", "@")):
                    reference = "'" + reference
                rows.append([reference, row["label"], *(row["votes"][model] for model in STATE["models"])])
            return attach_csv("demo-predictions.csv", [
                "case", "displayed label", *STATE["models"],
            ], rows)
    return HttpResponse(status=404)


urlpatterns = [
    path("login/", sign_in, name="login"), path("register/", register, name="register"),
    path("logout/", sign_out, name="logout"), path("profile/", profile, name="profile"),
    path("users/", remote_users, name="remote_users"),
    path("", prediction, name="prediction"), path("training/", training, name="training"),
    path("reports/", reports, name="reports"),
    path("predictions/<int:prediction_id>/", patient_result, name="patient_result"),
    path("charts/bar/", accuracy_chart, name="accuracy_chart"),
    path("provider/ratios/", provider_ratio, name="provider_ratio"),
    path("assets/interface-reference.png", reference_background, name="reference_background"),
    path("download/<str:kind>/", download, name="download"),
]

if __name__ == "__main__":
    import sys
    import django

    django.setup()
    if len(sys.argv) == 1:
        sys.argv += ["runserver", "127.0.0.1:5075"]
    if sys.argv[1] == "runserver":
        # Disable reloading so the startup connection keeps the shared RAM database alive.
        if "--noreload" not in sys.argv:
            sys.argv.append("--noreload")
        prepare_demo()
    execute_from_command_line(sys.argv)
