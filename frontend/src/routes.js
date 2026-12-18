export const adminPages = [
  ['dashboard', 'Overview', 'LayoutDashboard'],
  ['bookings', 'Bookings', 'Ticket', 'booking.read'],
  ['flights', 'Flight search', 'Search', 'flight.search'],
  ['customers', 'Customers', 'Users', 'customer.read'],
  ['airlines', 'Airlines', 'Building2', 'airline.read'],
  ['passengers', 'Passengers', 'ContactRound', 'booking.read'],
  ['cancellations', 'Cancellations', 'CircleX', 'booking.cancel'],
  ['employees', 'Employees', 'BriefcaseBusiness', 'employee.manage'],
  ['payments', 'Payments', 'CreditCard', 'finance.read'],
  ['refunds', 'Refunds', 'RotateCcw', 'finance.read'],
  ['finance', 'Finance', 'Wallet', 'finance.read'],
  ['reports', 'Reports', 'ChartNoAxesCombined', 'report.read'],
  ['agent', 'Travel assistant', 'Bot', 'assistant.use'],
  ['notifications', 'Notifications', 'Bell', 'notification.send'],
  ['support', 'Support requests', 'CircleHelp', 'support.manage'],
  ['audit', 'Audit log', 'ClipboardList', 'audit.read'],
  ['settings', 'Settings', 'Settings', 'settings.read'],
]

export const customerPages = [
  ['dashboard', 'Overview', 'LayoutDashboard'],
  ['flights', 'Flight search', 'Search'],
  ['bookings', 'My bookings', 'Ticket'],
  ['trips', 'My trips', 'Luggage'],
  ['passengers', 'Travelers', 'ContactRound'],
  ['agent', 'Travel assistant', 'Bot'],
  ['notifications', 'Notifications', 'Bell'],
  ['profile', 'Profile', 'UserRound'],
  ['support', 'Help', 'CircleHelp'],
]

export function homeFor(user) {
  return user?.role === 'customer' ? '/customer/dashboard' : user ? '/admin/dashboard' : '/login'
}

export function availablePages(user) {
  return user.role === 'customer' ? customerPages : adminPages.filter(
    ([page, , , permission]) => (!permission || user.permissions.includes(permission)) &&
      (page !== 'agent' || user.permissions.includes('flight.search')),
  )
}
