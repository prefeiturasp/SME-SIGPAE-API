import { When, Then } from 'cypress-cucumber-preprocessor/steps'

function credenciais(perfil) {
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
	expect(usuarios).to.have.property(perfil)
	const login = Cypress.env(usuarios[perfil])
	const password = Cypress.env('senha')
	expect(Boolean(login && password), 'credenciais configuradas para ' + perfil).to.eq(true)
	return { login, password }
}

When('realizo o login da API com o usuario coordenador de logistica', function () {
	return cy.requisitar_login_api({ body: credenciais('COORDENADOR_LOGISTICA') }).then((response) => { this.response = response })
})

When('realizo login da API com perfil {string}', function (perfil) {
	return cy.requisitar_login_api({ body: credenciais(perfil) }).then((response) => { this.response = response })
})

Then('o login da API deve retornar status 200 e token de acesso', function () {
	expect(this.response.status).to.eq(200)
	// Assercoes booleanas evitam expor tokens em mensagens de falha.
	for (const campo of ['access', 'refresh']) {
		const token = this.response.body[campo]
		expect(typeof token === 'string' && /^[\w-]+\.[\w-]+\.[\w-]+$/.test(token), campo + ' JWT valido').to.eq(true)
	}
	expect(Boolean(this.response.body.password || this.response.body.senha), 'senha ausente na resposta').to.eq(false)
})

When('realizo login da API com dados {string}', function (caso) {
	const body = caso === 'ausentes' ? {} : { login: 'cypress.usuario.inexistente.987654321', password: 'senha-invalida' }
	return cy.requisitar_login_api({ body }).then((response) => { this.response = response })
})

When('acesso login da API usando metodo {string}', function (method) {
	return cy.requisitar_login_api({ method }).then((response) => { this.response = response })
})

Then('login da API rejeita a requisicao com status {int}', function (status) {
	expect(this.response.status).to.eq(status)
	expect(this.response.body.detail).to.be.a('string').and.not.be.empty
	for (const campo of ['access', 'refresh', 'token']) expect(Object.hasOwn(this.response.body, campo), 'erro sem ' + campo).to.eq(false)
})
