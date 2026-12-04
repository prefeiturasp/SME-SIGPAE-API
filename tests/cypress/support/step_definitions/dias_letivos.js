import { Given, When, Then, After } from 'cypress-cucumber-preprocessor/steps'

const parametros = { ano: 2025, mes: 11 }

function consultar(usuario, contexto) {
	cy.consultar_dias_letivos({
		...parametros,
		usuario,
		senha: Cypress.env('senha'),
	}).then((response) => {
		contexto.response = response
	})
}

When('consulto os dias letivos com um usuario CODAE', function () {
	consultar(Cypress.env('usuario_codae'), this)
})

When('consulto os dias letivos com um usuario diretor de UE', function () {
	consultar(Cypress.env('usuario_diretor_ue'), this)
})

Then('a consulta de dias letivos retorna status 200 e uma lista valida', function () {
	expect(this.response.status, JSON.stringify(this.response.body)).to.eq(200)
	expect(this.response.body).to.be.an('array')
	this.response.body.forEach((dia) => {
		expect(dia).to.have.all.keys(
			'uuid', 'data', 'lotes', 'tipos_unidade_escolar', 'periodos_escolares',
			'unidades_escolares', 'editais_numeros',
		)
		expect(dia.uuid).to.be.a('string').and.not.be.empty
		expect(dia.data).to.match(/^\d{4}-\d{2}-\d{2}$/)
		expect(dia.lotes).to.be.an('array')
		expect(dia.tipos_unidade_escolar).to.be.an('array')
		expect(dia.periodos_escolares).to.be.an('array')
		expect(dia.unidades_escolares).to.be.a('string')
		expect(dia.editais_numeros).to.be.a('string')
	})
})

Then('a consulta de dias letivos retorna status 403 e mensagem de permissao', function () {
	expect(this.response.status, JSON.stringify(this.response.body)).to.eq(403)
	expect(this.response.body.detail).to.be.a('string').and.not.be.empty
})

When('executo {string} em dias letivos na rota {string} com acesso {string}', function (metodo, rota, acesso) {
	const autenticado = acesso === 'autenticado'
	if (autenticado) cy.autenticar_login(Cypress.env('usuario_codae'), Cypress.env('senha'))
	else cy.clearCookies()
	const caminho = rota === 'detalhe' ? '00000000-0000-0000-0000-000000000000' : rota === 'calendario' ? 'calendario' : ''
	cy.executar_dias_letivos(metodo, caminho, ['POST', 'PUT', 'PATCH'].includes(metodo) ? {} : undefined, parametros, autenticado).then((response) => { this.response = response })
})

Then('a operacao de dias letivos retorna {int}', function (status) {
	expect(this.response.status).to.eq(status)
	if (status === 401) expect(this.response.body.detail).to.be.a('string').and.not.be.empty
})

Then('o cadastro de dias letivos informa campos obrigatorios', function () {
	for (const campo of ['recorrencias', 'lotes', 'tipos_unidades']) expect(this.response.body[campo]).to.be.an('array').and.not.be.empty
})

function normalizarData(data) {
	return /^\d{2}\/\d{2}\/\d{4}$/.test(data) ? data.split('/').reverse().join('-') : data
}

function consultarReferencia(rota) {
	return cy.request({
		url: `${Cypress.config('baseUrl')}api/${rota}/`,
		qs: { limit: 1 },
		headers: { Authorization: `JWT ${globalThis.token}` },
		log: false,
	}).then((response) => {
		expect(response.status, `Consulta de ${rota}`).to.eq(200)
		const registros = Array.isArray(response.body) ? response.body : response.body.results
		expect(registros, `Referencia disponivel em ${rota}`).to.be.an('array').and.not.be.empty
		expect(registros[0].uuid).to.be.a('string').and.not.be.empty
		return registros[0].uuid
	})
}

Given('que existe um dia letivo temporario para consultar', function () {
	const hoje = new Date()
	const ano = hoje.getFullYear() + 1
	const mes = hoje.getMonth() + 1
	const filtros = { ano, mes }
	const referencias = {}

	return cy.autenticar_login(Cypress.env('usuario_codae'), Cypress.env('senha'))
		.then(() => consultarReferencia('lotes'))
		.then((uuid) => { referencias.lote = uuid })
		.then(() => consultarReferencia('tipos-unidade-escolar'))
		.then((uuid) => { referencias.tipo = uuid })
		.then(() => consultarReferencia('periodos-escolares'))
		.then((uuid) => { referencias.periodo = uuid })
		.then(() => cy.executar_dias_letivos('GET', '', undefined, filtros))
		.then((response) => {
			expect(response.status).to.eq(200)
			expect(response.body).to.be.an('array')
			const datasOcupadas = new Set(response.body.map((dia) => normalizarData(dia.data)))
			const diasNoMes = new Date(ano, mes, 0).getDate()
			const datas = Array.from({ length: diasNoMes }, (_, indice) =>
				`${ano}-${String(mes).padStart(2, '0')}-${String(indice + 1).padStart(2, '0')}`,
			)
			const data = datas.find((candidata) => !datasOcupadas.has(candidata))
			expect(data, 'Data futura livre para preparar o dia letivo').to.be.a('string')
			const dia = Number(data.slice(-2))
			const dataFormatada = `${String(dia).padStart(2, '0')}/${String(mes).padStart(2, '0')}/${ano}`
			this.dataDiaTemporario = data
			const body = {
				recorrencias: [{
					data_inicial: dataFormatada,
					data_final: dataFormatada,
					periodos_escolares: [referencias.periodo],
					dias_semana: [String((new Date(ano, mes - 1, dia).getDay() + 6) % 7)],
				}],
				lotes: [referencias.lote],
				tipos_unidades: [referencias.tipo],
				unidades_educacionais: [],
			}
			return cy.executar_dias_letivos('POST', '', body)
		}).then((response) => {
			expect(response.status, 'Criacao do dia letivo temporario: ' + JSON.stringify(response.body)).to.eq(201)
			return cy.executar_dias_letivos('GET', '', undefined, filtros)
		}).then((response) => {
			expect(response.status).to.eq(200)
			expect(response.body).to.be.an('array')
			const criados = response.body.filter((dia) =>
				normalizarData(dia.data) === this.dataDiaTemporario &&
				dia.lotes.some((lote) => lote.uuid === referencias.lote) &&
				dia.periodos_escolares.some((periodo) => periodo.uuid === referencias.periodo),
			)
			this.diasLetivosCriados = criados.map((dia) => dia.uuid)
			expect(criados, 'Dia letivo criado para consultar o detalhe').to.have.length(1)
			this.diaConsultado = criados[0]
		})
})

After({ tags: '@dia_letivo_temporario' }, function () {
	for (const uuid of this.diasLetivosCriados || []) {
		cy.executar_dias_letivos('DELETE', uuid).then((response) => {
			expect(response.status, 'Limpeza do dia letivo temporario').to.eq(204)
		})
	}
})

When('consulto o detalhe de um dia letivo existente', function () {
	return cy.executar_dias_letivos('GET', this.diaConsultado.uuid).then((response) => {
		this.response = response
	})
})

Then('o detalhe de dias letivos corresponde ao UUID consultado', function () {
	expect(this.response.body.uuid).to.eq(this.diaConsultado.uuid)
	expect(this.response.body.data).to.eq(this.diaConsultado.data)
	expect(this.response.body).to.include.all.keys('lotes', 'tipos_unidades', 'unidades_educacionais', 'periodos_escolares')
})

Then('o calendario de dias letivos retorna uma lista', function () {
	expect(this.response.body).to.be.an('array')
})

When('consulto {string} de dias letivos sem filtros obrigatorios', function (rota) {
	cy.autenticar_login(Cypress.env('usuario_codae'), Cypress.env('senha'))
	cy.executar_dias_letivos('GET', rota === 'calendario' ? 'calendario' : '').then((response) => { this.response = response })
})

Then('dias letivos informa os filtros obrigatorios', function () {
	for (const campo of ['ano', 'mes']) expect(this.response.body[campo]).to.be.an('array').and.not.be.empty
})
