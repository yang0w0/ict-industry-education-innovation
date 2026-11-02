package main

func (m *Manager) maxConcurrency() int {
	if m.c.MaxConcurrency == 0 {
		return 200
	}
	return m.c.MaxConcurrency
}
func (m *Manager) resourceAllows(mode string) bool {
	return m.resource != nil && (m.resource.Mode == mode || m.resource.Mode == "hybrid" && (mode == "mock" || mode == "real"))
}
