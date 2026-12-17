"""Valid, PII-free sample payloads - one per track."""
EDU = [{"institution": "Example Institute of Technology", "degree": "B.Tech", "field_of_study": "Computer Science", "start": "2023", "end": "2027"}]
EXP = [{"role": "Intern", "organization": "Acme Labs", "start": "2026-05", "end": "2026-07", "bullets": ["Built an internal dashboard"]}]

AI_ML = {
    "summary": "Third-year CS student focused on applied machine learning.",
    "education": EDU, "experience": EXP,
    "projects": [{"name": "ShelfSense", "models_and_methods": ["vision-language model"], "datasets": ["Open Library"], "frameworks": ["PyTorch"], "metrics": ["F1 0.91"]}],
    "publications": [{"title": "A small study", "year": "2026"}],
    "competitions": [{"name": "Kaggle playground", "result": "Top 10%"}],
    "skills": {"languages": ["Python"], "ml_frameworks": ["PyTorch", "scikit-learn"], "mlops_tools": ["Docker"]},
}
FRONTEND = {
    "summary": "Frontend developer who cares about accessible, animated interfaces.",
    "education": EDU, "experience": EXP,
    "projects": [{"name": "Storefront UI", "ui_stack": ["React", "Tailwind"], "design_tools": ["Figma"], "accessibility_and_performance": ["WCAG AA contrast"]}],
    "skills": {"languages": ["TypeScript"], "frameworks_libraries": ["React"], "styling_animation": ["CSS animations"], "design_tools": ["Figma"]},
}
FULL_STACK = {
    "summary": "Full-stack developer shipping React and Node.js apps.",
    "education": EDU, "experience": EXP,
    "projects": [{"name": "RAG chatbot", "frontend_stack": ["Next.js"], "backend_stack": ["Node.js", "FastAPI"], "databases": ["PostgreSQL"], "deployment": ["Docker"]}],
    "skills": {"languages": ["JavaScript", "TypeScript"], "frontend": ["React"], "backend": ["Node.js"], "databases": ["SQLite"]},
}
CYBER = {
    "summary": "Security-focused student with hands-on lab experience.",
    "education": EDU, "experience": EXP,
    "projects": [{"name": "Home SOC lab", "tools": ["Wazuh", "Splunk"], "vulnerability_classes": ["SQL injection"], "standards_referenced": ["OWASP Top 10"]}],
    "ctfs_and_programs": [{"name": "PicoCTF", "result": "Top 5%"}],
    "skills": {"languages": ["Python", "Bash"], "security_tools": ["Burp Suite", "Nmap"], "domains": ["web application security"], "frameworks_standards": ["MITRE ATT&CK"]},
    "certifications": ["CompTIA Security+"],
}
BY_TRACK = {"ai_ml": AI_ML, "frontend_web": FRONTEND, "full_stack": FULL_STACK, "cybersecurity": CYBER}
