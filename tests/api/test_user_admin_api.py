"""Administração de usuários pela API (SPEC autenticação: RF-06, RS-12, CA-AC-19)."""
API = "/api/v1/admin/users/"


def test_only_the_system_admin_manages_users(client_as, admin_client):
    administrative = client_as("ADMINISTRATIVO", sector="ADMINISTRACAO")
    assert administrative.get(API).status_code == 403
    assert administrative.post(API, json={}).status_code == 403
    assert admin_client.get(API).status_code == 200


def test_admin_creates_accounts_with_hashed_passwords_and_valid_links(admin_client, client, fake_cpf, db_rows):
    doctor = client.post("/api/v1/professionals", json={
        "full_name": "Dra. Conta (fictícia)", "professional_type": "MEDICO", "registry_number": "CRM-CONTA 1"}).json()
    psychologist = client.post("/api/v1/professionals", json={
        "full_name": "Psic. Conta (fictício)", "professional_type": "PSICOLOGO", "registry_number": "CRP-CONTA 1"}).json()
    base = {"full_name": "Conta Médica Fictícia", "cpf": fake_cpf(), "phone": None}

    weak = admin_client.post(API, json={**base, "email": "fraca@healthos.example", "password": "1234567890",
                                        "role": "MEDICO", "professional_id": doctor["id"]})
    assert weak.status_code == 400
    wrong_type = admin_client.post(API, json={**base, "email": "tipo@healthos.example", "password": "Senha-Forte-Conta-1",
                                              "role": "MEDICO", "professional_id": psychologist["id"]})
    assert wrong_type.status_code == 400
    health_as_doctor = admin_client.post(API, json={**base, "email": "ps@healthos.example",
                                                    "password": "Senha-Forte-Conta-1", "role": "PROFISSIONAL_SAUDE",
                                                    "professional_id": doctor["id"]})
    assert health_as_doctor.status_code == 400
    no_patient = admin_client.post(API, json={**base, "email": "pac@healthos.example",
                                              "password": "Senha-Forte-Conta-1", "role": "PACIENTE"})
    assert no_patient.status_code == 400
    unknown_role = admin_client.post(API, json={**base, "email": "x@healthos.example",
                                                "password": "Senha-Forte-Conta-1", "role": "SUPERUSUARIO"})
    assert unknown_role.status_code == 400

    created = admin_client.post(API, json={**base, "email": "Conta.Medica@HealthOS.example",
                                           "password": "Senha-Forte-Conta-1", "role": "MEDICO",
                                           "professional_id": doctor["id"]})
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["role"] == "MEDICO" and body["is_demo"] is False and "password" not in body
    assert body["email"] == "conta.medica@healthos.example"
    stored = db_rows("SELECT password_hash FROM users WHERE email = :e", e="conta.medica@healthos.example")[0][0]
    assert stored.startswith("scrypt$") and "Senha-Forte-Conta-1" not in stored
    duplicate = admin_client.post(API, json={**base, "email": "outra@healthos.example", "cpf": fake_cpf(),
                                             "password": "Senha-Forte-Conta-1", "role": "MEDICO",
                                             "professional_id": doctor["id"]})
    assert duplicate.status_code == 409  # profissional já vinculado a outra conta


def test_admin_cannot_change_own_role_or_deactivate_self(admin_client):
    me = admin_client.get("/api/v1/auth/me").json()
    assert admin_client.put(f"{API}{me['user_id']}/role", json={"role": "MEDICO"}).status_code == 403
    assert admin_client.delete(f"{API}{me['user_id']}").status_code == 403
    assert admin_client.patch(f"{API}{me['user_id']}", json={"is_active": False}).status_code == 403
    assert admin_client.get("/api/v1/auth/me").status_code == 200


def test_demo_accounts_cannot_be_promoted(admin_client, accounts, db_rows):
    email = accounts.make("ADMINISTRATIVO", sector="ADMINISTRACAO", is_demo=True)
    user_id = db_rows("SELECT id FROM users WHERE email = :e", e=email)[0][0]
    import uuid
    response = admin_client.put(f"{API}{uuid.UUID(hex=user_id)}/role", json={"role": "ADMIN_SISTEMA"})
    assert response.status_code == 403
