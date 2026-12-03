import { When, Then } from 'cypress-cucumber-preprocessor/steps'

const uuidRegex = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const periodo = { mes: '11', ano: '2026' }
let escolaReferencia

function consultar(contexto, opcoes) {
	return cy.executar_log_alunos_faixa_dia(opcoes).then((response) => { contexto.response = response })
}

function filtrosBase() {
	return { escola_uuid: escolaReferencia.uuid, ...periodo }
}

function comPerfil(perfil, executar) {
	if (escolaReferencia) return autenticarLogsFaixa(perfil).then(executar)
	// A conta CEI fornece somente a referencia da escola; a consulta final usa o perfil do cenario.
	return autenticarLogsFaixa('CEI').then(() => cy.consultar_escola_referencia_log_alunos()).then((response) => {
		expect(response.status, 'escola de referencia').to.eq(200)
		const instituicao = response.body.vinculo_atual.instituicao
		expect(instituicao.uuid).to.match(uuidRegex)
		escolaReferencia = { uuid: instituicao.uuid, nome: instituicao.nome }
	}).then(() => autenticarLogsFaixa(perfil)).then(executar)
}

function validarLog(item) {
	expect(item).to.include.all.keys('escola', 'periodo_escolar', 'dia', 'faixa_etaria', 'data', 'quantidade')
	expect(item.escola).to.eq(escolaReferencia.nome)
	expect(item.periodo_escolar).to.be.a('string').and.not.be.empty
	expect(item.quantidade).to.be.a('number').and.at.least(0)
	expect(Number.isInteger(item.quantidade)).to.eq(true)
	expect(item.dia).to.match(/^\d{2}$/)
	expect(item.data).to.match(/^\d{2}\/\d{2}\/\d{4}$/)
	expect(item.dia).to.eq(item.data.slice(0, 2))
	expect(item.data.slice(3, 5)).to.eq(periodo.mes)
	expect(item.data.slice(6)).to.eq(periodo.ano)
	expect(item.faixa_etaria.uuid).to.match(uuidRegex)
}

When('consulto logs de alunos por faixa etaria e dia com perfil {string}', function (perfil) {
	this.perfilLogFaixa = perfil
	return comPerfil(perfil, () => consultar(this, { qs: filtrosBase() }))
})

Then('logs de alunos por faixa etaria e dia retorna status {int}', function (status) {
	expect(this.response.status).to.eq(status)
	if ([401, 403, 405].includes(status)) expect(this.response.body.detail).to.be.a('string').and.not.be.empty
})

Then('os logs de alunos retornam uma lista valida sem paginacao', function () {
	expect(this.response.body).to.be.an('array').and.not.be.empty
	this.response.body.forEach(validarLog)
})

When('consulto logs de alunos por faixa etaria e dia com acesso {string}', function (acesso) {
	cy.clearCookies()
	return consultar(this, { token: acesso === 'ausente' ? null : 'token-invalido', qs: { escola_uuid: '00000000-0000-0000-0000-000000000000', ...periodo } })
})

When('executo metodo {string} nao publicado nos logs de alunos com perfil {string}', function (method, perfil) {
	return comPerfil(perfil, () => consultar(this, { method, qs: filtrosBase(), body: ['POST', 'PUT', 'PATCH'].includes(method) ? {} : undefined }))
})

When('filtro logs de alunos pelo campo {string} com valor {string} e perfil {string}', function (campo, valor, perfil) {
	return comPerfil(perfil, () => consultar(this, { qs: { ...filtrosBase(), [campo]: valor } }))
})

Then('os logs de alunos retornam lista vazia', function () {
	expect(this.response.body).to.deep.eq([])
})

Then('os logs de alunos informam escola UUID invalida', function () {
	expect(this.response.body.escola_uuid).to.be.an('array').and.not.be.empty
})

When('filtro logs de alunos por {string} a partir de registro existente com perfil {string}', function (filtro, perfil) {
	return comPerfil(perfil, () => cy.executar_log_alunos_faixa_dia({ qs: filtrosBase() })).then((response) => {
		expect(response.status).to.eq(200)
		expect(response.body, 'logs da escola de referencia em 11/2026').to.be.an('array').and.not.be.empty
		const referencia = response.body[0]
		this.periodoLog = referencia.periodo_escolar
		this.diasLog = [...new Set(response.body.map((log) => log.dia))].slice(0, 2)
		this.filtroLog = filtro
		const qs = filtrosBase()
		if (['periodo', 'combinado'].includes(filtro)) qs.nome_periodo_escolar = this.periodoLog
		if (['dias', 'combinado'].includes(filtro)) qs.dias = this.diasLog.join(',')
		return consultar(this, { qs })
	})
})

Then('os logs de alunos respeitam os filtros solicitados', function () {
	expect(this.response.body).to.be.an('array').and.not.be.empty
	this.response.body.forEach((log) => {
		validarLog(log)
		if (['periodo', 'combinado'].includes(this.filtroLog)) expect(log.periodo_escolar).to.eq(this.periodoLog)
		if (['dias', 'combinado'].includes(this.filtroLog)) expect(this.diasLog).to.include(log.dia)
	})
})

function autenticarLogsFaixa(perfil) {
	const usuarios = {
		COORDENADOR_LOGISTICA: 'usuario_coordenador_logistica',
		COORDENADOR_CODAE_DILOG_LOGISTICA: 'usuario_coordenador_codae_dilog_logistica',
		COORDENADOR_SUPERVISAO_NUTRICAO: 'usuario_coordenador_supervisao_nutricao',
		DILOG_CRONOGRAMA: 'usuario_dilog_cronograma', DILOG_QUALIDADE: 'usuario_dilog_qualidade',
		ABASTECIMENTO: 'usuario_abastecimento', DIRETOR_UE: 'usuario_diretor_ue',
		CODAE: 'usuario_codae', GPCODAE: 'usuario_gpcodae', DRE: 'usuario_dre',
		CLASSIFICACOES_DIETA: 'usuario_classificacoes_dieta', USUARIO_ESCOLA_CEI_ADMIN: 'usuario_escola_cei_admin',
		MEDICAO: 'usuario_medicao', DISTRIBUIDOR: 'usuario_distribuidor',
		EMEF: 'usuario_emef', CEMEI: 'usuario_cemei', CEI: 'usuario_cei', CCI: 'usuario_cci',
		DILOG_DIRETORIA: 'usuario_dilog_diretoria', ADMINISTRADOR_EMPRESA: 'usuario_administrador_empresa',
	}
	expect(Object.hasOwn(usuarios, perfil), 'perfil ' + perfil + ' esta mapeado').to.eq(true)
	const usuario = Cypress.env(usuarios[perfil])
	expect(typeof usuario === 'string' && usuario.length > 0, 'credencial de ' + perfil).to.eq(true)
	return cy.autenticar_login(usuario, Cypress.env('senha'))
}
