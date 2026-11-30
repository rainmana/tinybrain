//go:build ignore

// Copy into the historical Tinybrain v2.0 module at ff724f1.
// Run go run generate-pocketbase.go to print the fresh fixture database path.
package main

import (
	"context"
	"fmt"
	"log"
	"os"
	"path/filepath"

	"github.com/pocketbase/dbx"
	"github.com/pocketbase/pocketbase/migrations"
	"github.com/pocketbase/pocketbase/models"
	"github.com/pocketbase/pocketbase/tools/migrate"

	"tinybrain-v2/internal/database"
)

func check(err error) {
	if err != nil {
		log.Fatal(err)
	}
}

func main() {
	if len(os.Args) != 1 {
		log.Fatal("usage: generate-pocketbase")
	}
	dir, err := os.MkdirTemp("", "tinybrain-v2-fixture-")
	check(err)
	client, err := database.NewSimplePocketBaseClient(filepath.Join(dir, "pb_data"))
	check(err)
	app := client.GetApp()
	runner, err := migrate.NewRunner(app.DB(), migrations.AppMigrations)
	check(err)
	_, err = runner.Up()
	check(err)
	check(client.Bootstrap(context.Background()))
	save := func(table string, fields map[string]any) string {
		c, err := app.Dao().FindCollectionByNameOrId(table)
		check(err)
		record := models.NewRecord(c)
		for k, v := range fields {
			record.Set(k, v)
		}
		check(app.Dao().SaveRecord(record))
		return record.Id
	}
	session := func(name string) string {
		return save("sessions", map[string]any{"name": name, "task_type": "general", "status": "active"})
	}
	entry := func(id, title string) string {
		return save("memory_entries", map[string]any{"session_id": id, "title": title, "content": "Local notebook fixture", "category": "note", "priority": 2, "confidence": 0.75})
	}
	link := func(a, b string) {
		save("relationships", map[string]any{"source_id": a, "target_id": b, "type": "references", "strength": 0.5})
	}
	a, b := session("Alpine journal"), session("Meadow journal")
	first, second := entry(a, "Granite"), entry(b, "Quartz")
	entry("absentsession01", "Loose leaf")
	link(first, second)
	link(first, "absententry0001")
	save("context_snapshots", map[string]any{"session_id": a, "name": "Index", "context_data": map[string]any{"pages": 2}})
	save("task_progress", map[string]any{"session_id": b, "task_name": "Catalogue", "stage": "review", "status": "open", "progress_percentage": 10})
	// The fresh PocketBase setup includes disposable token secrets in its settings.
	// VACUUM INTO copies only live pages after those settings have been removed.
	_, err = app.DB().NewQuery("DELETE FROM _params").Execute()
	check(err)
	_, err = app.DB().NewQuery("VACUUM INTO {:dest}").Bind(dbx.Params{"dest": filepath.Join(dir, "fixture.db")}).Execute()
	check(err)
	check(app.ResetBootstrapState())
	fmt.Println(filepath.Join(dir, "fixture.db"))
}
