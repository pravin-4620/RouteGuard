// Local notifications are triggered by the open planner. No background GPS.
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(
    self.clients
      .matchAll({ type: "window", includeUncontrolled: true })
      .then((tabs) => {
        const app = tabs.find(
          (tab) => new URL(tab.url).origin === self.location.origin,
        );
        return app ? app.focus() : self.clients.openWindow("/");
      }),
  );
});
