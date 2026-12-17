"""Realistic resume text (with the fixture user's contact details in it) + a grounded model reply."""

AI_ML_LINES = [
    "ASHA VERMA",
    "asha.verma@example.com | +91 98765 43210",
    "linkedin.com/in/asha-verma-dev | github.com/ashaverma42",
    "SUMMARY",
    "Third-year computer science student focused on applied machine learning.",
    "EDUCATION",
    "Example Institute of Technology - B.Tech Computer Science, 2023 - 2027",
    "EXPERIENCE",
    "Machine Learning Intern, Acme Labs, May 2026 - Jul 2026",
    "- Trained a PyTorch image classifier that reached an F1 score of 0.91",
    "- Built an internal dashboard for experiment tracking",
    "PROJECTS",
    "ShelfSense",
    "- Vision language model pipeline over the Open Library dataset using PyTorch",
    "SKILLS",
    "Python, PyTorch, scikit-learn, Docker, ASP.NET, Socket.io",
]

GOOD_AI_ML_REPLY = {
    "summary": "Third-year computer science student focused on applied machine learning.",
    "education": [{"institution": "Example Institute of Technology", "degree": "B.Tech", "field_of_study": "Computer Science",
                   "start": "2023", "end": "2027"}],
    "experience": [{"role": "Machine Learning Intern", "organization": "Acme Labs", "start": "May 2026", "end": "Jul 2026",
                    "bullets": ["Trained a PyTorch image classifier that reached an F1 score of 0.91",
                                "Built an internal dashboard for experiment tracking"]}],
    "projects": [{"name": "ShelfSense", "frameworks": ["PyTorch"], "datasets": ["Open Library"],
                  "models_and_methods": ["Vision language model"],
                  "bullets": ["Vision language model pipeline over the Open Library dataset using PyTorch"]}],
    "skills": {"languages": ["Python"], "ml_frameworks": ["PyTorch", "scikit-learn"], "mlops_tools": ["Docker"]},
}
