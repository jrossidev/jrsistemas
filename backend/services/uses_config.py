"""Dados fixos do cadastro de veículos no USES (Benali Rent a Car).

Fica separado do robô para o Flask conseguir validar os dados (por exemplo, se o modelo
da NF/CRLV é conhecido) sem precisar ter o Playwright instalado.

Como incluir um modelo novo (Argo, Pulse...):
  1. copie um PERFIL abaixo e ajuste (marca, modelo, FIPE, pneu, tanque, categoria, origem
     da compra e opcionais);
  2. em MODELOS, ligue um trecho do nome do modelo COMO VEM NO CRLV (minúsculo) ao perfil.
     Ex.: CRLV "FIAT/STRADA ENDURAN CS13" -> chave "strada enduran cs".
"""
from datetime import datetime

# Comuns a todos os modelos
FIXOS = {
    "cidade_emplacamento": "MARINGÁ",
    "combustivel": "Flex",
    "km": "1",
    "tipo_locacao": "Mensal",
    "filial": "Benali Rent a Car",
    "assistencia24h": "Sim",
    "situacao": "Ativo",
    "observacao": "BENALI RENT A CAR LTDA.",
    "compra_km": "1",
    "hora_compra": "08:00",
}

# id do checkbox -> (nome do opcional, texto do campo ao lado ou "")
# Os ids seguem a ordem da tela em 2 colunas: coluna da esquerda = 00, 20, 40... e a da
# direita = 14, 34, 54... (de 20 em 20). Confirme no teste "sem salvar" (print dos opcionais).
OPCIONAIS_SAVEIRO = {
    "check00": ("2 Portas", ""),
    "check20": ("AIR BAG", ""),
    "check40": ("Antena", ""),
    "check54": ("Ar-condicionado", ""),
    "check60": ("Auto Som", "BRIDA"),
    "check74": ("Capota Maritima", "BENALI"),
    "check80": ("Chave Canivete", ""),
    "check100": ("Direcao Hidraulica", ""),
    "check114": ("Freios ABS", ""),
    "check120": ("Insufilm", "BRIDA"),
    "check134": ("Kit Alto Falante", "BRIDA"),
    "check160": ("Rack", ""),
    "check174": ("Rastreador", "BENALI"),
    "check194": ("Trava Eletrica", ""),
    "check200": ("Vidro Eletrico Dianteiro", ""),
}

# Strada Endurance CS (conferido no cadastro da UCL1B38): sem Direção Hidráulica, com Alarme
# e a Antena é "VIA VERDI". O id do Alarme (check34) foi deduzido pela ordem da tela.
OPCIONAIS_STRADA_CS = {
    "check00": ("2 Portas", ""),
    "check20": ("AIR BAG", ""),
    "check34": ("Alarme", ""),
    "check40": ("Antena", "VIA VERDI"),
    "check54": ("Ar-condicionado", ""),
    "check60": ("Auto Som", "BRIDA"),
    "check74": ("Capota Maritima", "BENALI"),
    "check80": ("Chave Canivete", ""),
    "check114": ("Freios ABS", ""),
    "check120": ("Insufilm", "BRIDA"),
    "check134": ("Kit Alto Falante", "BRIDA"),
    "check160": ("Rack", ""),
    "check174": ("Rastreador", "BENALI"),
    "check194": ("Trava Eletrica", ""),
    "check200": ("Vidro Eletrico Dianteiro", ""),
}

# Itens comuns usados nos veículos leves da frota. Os acessórios instalados pela Benali
# seguem a convenção dos perfis existentes (Insulfilm BRIDA e Rastreador BENALI); valide no
# teste sem salvar antes do primeiro cadastro de cada versão.
OPCIONAIS_LEVES = {
    "check14": ("4 Portas", ""),
    "check20": ("AIR BAG", ""),
    "check54": ("Ar-condicionado", ""),
    "check114": ("Freios ABS", ""),
    "check120": ("Insufilm", "BRIDA"),
    "check174": ("Rastreador", "BENALI"),
    "check194": ("Trava Eletrica", ""),
    "check200": ("Vidro Eletrico Dianteiro", ""),
}

OPCIONAIS_PICAPE_CD = {
    "check14": ("4 Portas", ""),
    "check20": ("AIR BAG", ""),
    "check54": ("Ar-condicionado", ""),
    "check74": ("Capota Maritima", "BENALI"),
    "check114": ("Freios ABS", ""),
    "check120": ("Insufilm", "BRIDA"),
    "check174": ("Rastreador", "BENALI"),
    "check194": ("Trava Eletrica", ""),
    "check200": ("Vidro Eletrico Dianteiro", ""),
}

PERFIL_SAVEIRO = {
    "marca": "VW - VolksWag",
    "modelo": "Saveiro Robust 1.6 Total Flex 16V",
    "fipe": "Saveiro Robust 1.6 Total Flex 16V",
    "medida_pneu": "205/60R15",
    "tanque_litros": "55",
    "categoria": "Categoria F",
    "compra_origem": "VW- SERVOPA - MARINGÁ - PR",
    "opcionais": OPCIONAIS_SAVEIRO,
}

PERFIL_STRADA_CS = {
    "marca": "FIAT",
    "modelo": "STRADA ENDURANCE CS 1.3",
    "fipe": "Strada Endurance 1.3 Flex 8V CS Plus",
    "medida_pneu": "195/65R15",
    "tanque_litros": "55",
    "categoria": "Categoria F",
    "compra_origem": "FIAT VIA VERDI - MARINGA",
    "opcionais": OPCIONAIS_STRADA_CS,
}

# Categorias internas A/B/C/D foram estimadas por porte/segmento para permitir o teste inicial;
# confirme no USES, pois essa classificação comercial não consta na NF ou no CRLV. Picapes F
# repetem a categoria que já está configurada para Saveiro e Strada CS.
PERFIL_ARGO_TREKKING = {
    "marca": "FIAT",
    "modelo": "ARGO TREKKING 1.3",
    "fipe": "Argo Trekking 1.3 8V Flex",
    "medida_pneu": "205/60R15",
    "tanque_litros": "48",
    "categoria": "Categoria C",
    "compra_origem": "FIAT VIA VERDI - MARINGA",
    "opcionais": OPCIONAIS_LEVES,
}

PERFIL_ARGO_DRIVE = {
    "marca": "FIAT",
    "modelo": "ARGO DRIVE 1.0",
    "fipe": "Argo Drive 1.0 6V Flex",
    "medida_pneu": "185/60R15",
    "tanque_litros": "48",
    "categoria": "Categoria B",
    "compra_origem": "FIAT VIA VERDI - MARINGA",
    "opcionais": OPCIONAIS_LEVES,
}

PERFIL_MOBI_LIKE = {
    "marca": "FIAT",
    "modelo": "MOBI LIKE 1.0",
    "fipe": "Mobi Like 1.0 Fire Flex 5p",
    "medida_pneu": "175/65R14",
    "tanque_litros": "47",
    "categoria": "Categoria A",
    "compra_origem": "FIAT VIA VERDI - MARINGA",
    "opcionais": OPCIONAIS_LEVES,
}

PERFIL_PULSE_DRIVE_MT = {
    "marca": "FIAT",
    "modelo": "PULSE DRIVE 1.3 MT",
    "fipe": "Pulse Drive 1.3 8V Flex Mec.",
    "medida_pneu": "195/60R16",
    "tanque_litros": "47",
    "categoria": "Categoria D",
    "compra_origem": "FIAT VIA VERDI - MARINGA",
    "opcionais": OPCIONAIS_LEVES,
}

PERFIL_STRADA_FREEDOM_CD = {
    "marca": "FIAT",
    "modelo": "STRADA FREEDOM CD 1.3",
    "fipe": "Strada Freedom CD 1.3 Firefly Flex Manual",
    "medida_pneu": "195/65R15",
    "tanque_litros": "55",
    "categoria": "Categoria F",
    "compra_origem": "FIAT VIA VERDI - MARINGA",
    "opcionais": OPCIONAIS_PICAPE_CD,
}

PERFIL_MONTANA_LT = {
    "marca": "CHEVROLET",
    "modelo": "MONTANA LT 1.2 TURBO",
    "fipe": "MONTANA LT 1.2 Turbo Flex 12V 4p Mec.",
    "medida_pneu": "215/55R17",
    "tanque_litros": "44",
    "categoria": "Categoria F",
    "compra_origem": "GM - ZACARIAS VEICULOS - MARINGA",
    "opcionais": OPCIONAIS_PICAPE_CD,
}

# trecho do modelo no CRLV/NF (minúsculo) -> perfil
MODELOS = {
    "saveiro robust": PERFIL_SAVEIRO,
    "saveiro cs rb": PERFIL_SAVEIRO,          # CRLV: VW/SAVEIRO CS RB MF
    "strada enduran cs": PERFIL_STRADA_CS,    # CRLV: FIAT/STRADA ENDURAN CS13
    "argo trekking": PERFIL_ARGO_TREKKING,
    "argo drive 1.0": PERFIL_ARGO_DRIVE,
    "mobi like": PERFIL_MOBI_LIKE,
    "pulse drive mt": PERFIL_PULSE_DRIVE_MT,
    "strada freedom cd": PERFIL_STRADA_FREEDOM_CD,
    "montana t lt": PERFIL_MONTANA_LT,
}

MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho",
         "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]


def perfil_modelo(modelo_nf):
    """Perfil completo do modelo = FIXOS + dados do modelo (o do modelo vence)."""
    texto = str(modelo_nf).lower()
    for chave, perfil in MODELOS.items():
        if chave in texto:
            return {**FIXOS, **perfil}
    raise ValueError(f"Modelo '{modelo_nf}' não está em MODELOS (backend/services/uses_config.py)")


def dados_modelo(modelo_nf):
    """Compatibilidade: (Modelo, Modelo FIPE)."""
    p = perfil_modelo(modelo_nf)
    return p["modelo"], p["fipe"]


def nf_sem_zeros(n):
    return str(n).strip().lstrip("0") or "0"


def data_br(s):
    s = str(s).strip()
    return datetime.strptime(s, "%Y-%m-%d").strftime("%d/%m/%Y") if "-" in s else s
