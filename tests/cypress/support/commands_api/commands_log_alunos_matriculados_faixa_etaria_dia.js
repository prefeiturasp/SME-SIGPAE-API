/// <reference types='cypress' />

Cypress.Commands.add('executar_log_alunos_faixa_dia', ({ method = 'GET', token = globalThis.token, qs, body } = {}) => {
	return cy.request({
		method, url: Cypress.config('baseUrl') + 'api/log-alunos-matriculados-faixa-etaria-dia/',
		qs, body, headers: token ? { Authorization: 'JWT ' + token } : {},
		failOnStatusCode: false, timeout: 60000, log: false,
	})
})

Cypress.Commands.add('consultar_escola_referencia_log_alunos', () => {
	return cy.request({
		method: 'GET', url: Cypress.config('baseUrl') + 'api/usuarios/meus-dados/',
		headers: { Authorization: 'JWT ' + globalThis.token },
		failOnStatusCode: false, timeout: 60000, log: false,
	})
})
