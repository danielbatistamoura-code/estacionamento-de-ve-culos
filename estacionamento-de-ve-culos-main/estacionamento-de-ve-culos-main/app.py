import uuid
from datetime import datetime
from flask import Flask, render_template, request, jsonify
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///flashpark.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ============================================================
# MODELOS DO BANCO DE DADOS (SQLite)
# ============================================================

class VeiculoPatio(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    vaga = db.Column(db.Integer, unique=True, nullable=False)
    placa = db.Column(db.String(10), unique=True, nullable=False)
    modelo = db.Column(db.String(50), nullable=False)
    categoria = db.Column(db.String(5), nullable=False)  # "1" Passeio, "2" Moto, "3" Utilitário
    entrada = db.Column(db.String(30), nullable=False)  # ISO String

class PlacaAutorizada(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    placa = db.Column(db.String(10), unique=True, nullable=False)

class HistoricoPagamento(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    placa = db.Column(db.String(10), nullable=False)
    modelo = db.Column(db.String(50), nullable=False)
    categoria = db.Column(db.String(5), nullable=False)
    entrada = db.Column(db.String(30), nullable=False)
    saida = db.Column(db.String(30), nullable=False)
    tempo = db.Column(db.String(30), nullable=False)
    valor = db.Column(db.Float, nullable=False)

# Cria as tabelas no banco de dados automaticamente
with app.app_context():
    db.create_all()

# ============================================================
# ROTAS DA API
# ============================================================

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/state', methods=['GET'])
def get_state():
    veiculos = VeiculoPatio.query.all()
    placas = PlacaAutorizada.query.all()
    historicos = HistoricoPagamento.query.order_by(HistoricoPagamento.id.desc()).all()

    faturamento_total = sum(h.valor for h in historicos)

    return jsonify({
        "token": str(uuid.uuid4()),
        "faturamento": round(faturamento_total, 2),
        "patios": [
            {
                "id": v.id,
                "vaga": v.vaga,
                "placa": v.placa,
                "modelo": v.modelo,
                "categoria": v.categoria,
                "entrada": v.entrada
            } for v in veiculos
        ],
        "placasAutorizadas": [p.placa for p in placas],
        "historico": [
            {
                "placa": h.placa,
                "modelo": h.modelo,
                "categoria": h.categoria,
                "entrada": h.entrada,
                "saida": h.saida,
                "tempo": h.tempo,
                "valor": h.valor
            } for h in historicos
        ]
    })

@app.route('/api/placas', methods=['POST'])
def add_placa():
    data = request.json
    placa = data.get('placa', '').strip().upper()
    if not placa:
        return jsonify({"erro": "Placa inválida"}), 400

    if PlacaAutorizada.query.filter_by(placa=placa).first():
        return jsonify({"erro": "Placa já está autorizada"}), 400

    nova = PlacaAutorizada(placa=placa)
    db.session.add(nova)
    db.session.commit()
    return jsonify({"mensagem": "Placa autorizada com sucesso!"})

@app.route('/api/placas/<placa>', methods=['DELETE'])
def remove_placa(placa):
    placa = placa.strip().upper()
    registro = PlacaAutorizada.query.filter_by(placa=placa).first()
    if not registro:
        return jsonify({"erro": "Placa não encontrada"}), 404

    db.session.delete(registro)
    db.session.commit()
    return jsonify({"mensagem": "Placa removida."})

@app.route('/api/placas/limpar', methods=['DELETE'])
def limpar_placas():
    PlacaAutorizada.query.delete()
    db.session.commit()
    return jsonify({"mensagem": "Todas as placas autorizadas foram removidas."})

@app.route('/api/importar-luxo', methods=['POST'])
def importar_luxo():
    carros = request.json.get('carros', [])
    adicionados = 0
    for c in carros:
        placa = c['placa'].replace('-', '').upper()
        if not PlacaAutorizada.query.filter_by(placa=placa).first():
            db.session.add(PlacaAutorizada(placa=placa))
            adicionados += 1
    db.session.commit()
    return jsonify({"adicionados": adicionados})

@app.route('/api/entrada', methods=['POST'])
def registrar_entrada():
    data = request.json
    placa = data.get('placa', '').upper()
    modelo = data.get('modelo', 'Não informado')
    categoria = str(data.get('categoria', '1'))

    # Verifica autorização
    if not PlacaAutorizada.query.filter_by(placa=placa).first():
        return jsonify({"erro": "Placa não autorizada! Cadastre-a antes de entrar."}), 403

    # Verifica se já está no pátio
    if VeiculoPatio.query.filter_by(placa=placa).first():
        return jsonify({"erro": "Este veículo já está estacionado no pátio."}), 400

    # Define intervalo de vagas (1-30 carros/utilitários, 31-40 motos)
    vagas_ocupadas = {v.vaga for v in VeiculoPatio.query.all()}
    if categoria == "2":
        intervalo = range(31, 41)
    else:
        intervalo = range(1, 31)

    vaga_livre = next((v for v in intervalo if v not in vagas_ocupadas), None)
    if not vaga_livre:
        return jsonify({"erro": "Não há vagas disponíveis para esta categoria."}), 400

    novo_veiculo = VeiculoPatio(
        vaga=vaga_livre,
        placa=placa,
        modelo=modelo,
        categoria=categoria,
        entrada=datetime.now().isoformat()
    )
    db.session.add(novo_veiculo)
    db.session.commit()
    return jsonify({"mensagem": f"Entrada registrada na vaga #{vaga_livre}!"})

@app.route('/api/checkout', methods=['POST'])
def registrar_checkout():
    data = request.json
    vaga = data.get('vaga')
    valor = float(data.get('valor', 0))
    tempo = data.get('tempo', '0 min')

    veiculo = VeiculoPatio.query.filter_by(vaga=vaga).first()
    if not veiculo:
        return jsonify({"erro": "Veículo não encontrado na vaga."}), 404

    registro_historico = HistoricoPagamento(
        placa=veiculo.placa,
        modelo=veiculo.modelo,
        categoria=veiculo.categoria,
        entrada=veiculo.entrada,
        saida=datetime.now().isoformat(),
        tempo=tempo,
        valor=valor
    )

    db.session.add(registro_historico)
    db.session.delete(veiculo)
    db.session.commit()
    return jsonify({"mensagem": "Checkout concluído e pagamento registrado!"})

if __name__ == '__main__':
    app.run(debug=True, port=5000)
